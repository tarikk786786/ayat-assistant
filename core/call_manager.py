"""
core/call_manager.py — Single authoritative CallManager for AYAT two-way calling.
States: IDLE, DIALING, RINGING, CONNECTING, ACTIVE, MUTED, ON_HOLD,
        RECONNECTING, ENDED, MISSED, FAILED.
Includes short-lived HMAC call tokens, replay/rate limits, outbound call policy,
and privacy-respecting call history (no recording by default).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from core.security_hub import audit_event, is_emergency_stopped, is_permitted, trigger_emergency_stop

from core.paths import data_dir

BASE_DIR = data_dir()
HISTORY_FILE = BASE_DIR / "memory" / "call_history.json"
POLICY_FILE = BASE_DIR / "config" / "call_policy.json"

MAX_AUDIO_FRAME_BYTES = 32_768
MAX_FRAMES_PER_SEC = 120


class CallState(str, Enum):
    IDLE = "IDLE"
    DIALING = "DIALING"
    RINGING = "RINGING"
    CONNECTING = "CONNECTING"
    ACTIVE = "ACTIVE"
    MUTED = "MUTED"
    ON_HOLD = "ON_HOLD"
    RECONNECTING = "RECONNECTING"
    ENDED = "ENDED"
    MISSED = "MISSED"
    FAILED = "FAILED"


_ACTIVE_STATES = {
    CallState.DIALING,
    CallState.RINGING,
    CallState.CONNECTING,
    CallState.ACTIVE,
    CallState.MUTED,
    CallState.ON_HOLD,
    CallState.RECONNECTING,
}

DEFAULT_CALL_POLICY: dict[str, Any] = {
    "allow_ayat_outbound": True,
    "triggers": {
        "reminders": True,
        "wakeup": True,
        "calendar": True,
        "completed_tasks": False,
        "verified_alerts": True,
        "emergencies": True,
        "checkins": False,
        "daily_briefing": True,
    },
    "quiet_start_hour": 23,
    "quiet_end_hour": 7,
    "max_calls_per_hour": 4,
    "ring_timeout_sec": 30,
    "allow_callback": True,
    "recording_consent": False,
    "transcript_retention": False,
    "default_phone": "",
}


class CallManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._secret = secrets.token_bytes(32)
        self._state = CallState.IDLE
        self._call_id: str | None = None
        self._direction: str = "incoming"  # incoming (phone->AYAT) | outgoing (AYAT->phone)
        self._reason: str = ""
        self._peer: str = "phone"
        self._started_at: float = 0.0
        self._connected_at: float = 0.0
        self._muted = False
        self._held = False
        self._timer: threading.Timer | None = None
        self._deadline = 0.0
        self._channel_id = ""
        self._missed_alert: tuple[str, str] | None = None
        self._video_enabled: bool = False
        self._speaker_on: bool = True
        self._seen_nonces: dict[str, float] = {}
        self._rate_window_start: float = 0.0
        self._rate_count: int = 0
        self._listeners: list[Callable[[dict[str, Any]], None]] = []

    def on_state_change(self, fn: Callable[[dict[str, Any]], None]) -> None:
        with self._lock:
            self._listeners.append(fn)

    def _emit(self) -> None:
        snap = self.snapshot()
        for fn in list(self._listeners):
            try:
                fn(snap)
            except Exception:
                pass

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            now = time.time()
            dur = int(now - self._connected_at) if self._connected_at and self._state in _ACTIVE_STATES else 0
            return {
                "state": self._state.value,
                "call_id": self._call_id,
                "direction": self._direction,
                "reason": self._reason,
                "peer": self._peer,
                "duration_sec": max(0, dur),
                "video_enabled": self._video_enabled,
                "speaker_on": self._speaker_on,
                "muted": self._muted,
                "on_hold": self._held,
            }

    def owns_call(self, cid: str) -> bool:
        with self._lock:
            return bool(cid) and cid == self._call_id and self._state in _ACTIVE_STATES

    def is_ringing(self, cid: str) -> bool:
        with self._lock:
            return cid == self._call_id and self._state == CallState.RINGING

    def is_active_or_connecting(self) -> bool:
        with self._lock:
            return self._state in _ACTIVE_STATES

    def can_accept_audio(self) -> bool:
        with self._lock:
            return self._state == CallState.ACTIVE and is_permitted("mic_enabled")

    def can_send_outbound_audio(self) -> bool:
        with self._lock:
            return self._state in (CallState.ACTIVE, CallState.MUTED)

    # ── Short-lived Call Tokens & Replay / Rate Protection ────────────────
    def issue_call_token(self, call_id: str, ttl_sec: int = 120) -> str:
        exp = int(time.time()) + max(10, ttl_sec)
        nonce = secrets.token_hex(8)
        payload = f"{call_id}:{exp}:{nonce}"
        sig = hmac.new(self._secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
        return f"{payload}:{sig}"

    def verify_call_token(self, token: str, consume_nonce: bool = False) -> tuple[bool, str]:
        try:
            call_id, exp_s, nonce, sig = token.strip().split(":", 3)
            exp = int(exp_s)
        except Exception:
            return False, "Malformed call token"
        if time.time() > exp:
            return False, "Call token expired"
        payload = f"{call_id}:{exp}:{nonce}"
        expected = hmac.new(self._secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
        if not hmac.compare_digest(sig, expected):
            return False, "Invalid call token signature"
        with self._lock:
            now = time.time()
            self._seen_nonces = {k: v for k, v in self._seen_nonces.items() if v > now}
            if consume_nonce:
                if nonce in self._seen_nonces:
                    return False, "Replay token rejected"
                self._seen_nonces[nonce] = float(exp)
        return True, call_id

    def check_audio_frame(self, frame_bytes: bytes) -> bool:
        if not frame_bytes or len(frame_bytes) > MAX_AUDIO_FRAME_BYTES:
            return False
        with self._lock:
            now = time.monotonic()
            if now - self._rate_window_start >= 1.0:
                self._rate_window_start = now
                self._rate_count = 0
            self._rate_count += 1
            return self._rate_count <= MAX_FRAMES_PER_SEC

    # ── Call Lifecycle Transitions ────────────────────────────────────────
    def start_call(
        self,
        direction: str = "incoming",
        reason: str = "Voice call",
        peer: str = "phone",
        video: bool = False,
        *,
        alert: tuple[str, str] | None = None,
        manual: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; calls are blocked."}
            if not is_permitted("mic_enabled") and direction == "incoming":
                return {"ok": False, "error": "Microphone is disabled in Security & Permissions."}
            if self._state in _ACTIVE_STATES:
                return {"ok": False, "error": f"Call already in progress ({self._state.value})."}

            if alert and not manual:
                from core.livekit_calling import evaluate_proactive_call
                event, summary = alert
                decision = evaluate_proactive_call(
                    "P0" if event == "emergencies" else "P1", event, summary
                )
                if decision["action"] != "call":
                    return {"ok": False, "error": decision.get("reason", decision["action"])}
            self._missed_alert = alert
            self._call_id = f"call-{secrets.token_hex(6)}"
            self._direction = "outgoing" if direction == "outgoing" else "incoming"
            self._reason = reason.strip() or "Voice call"
            self._peer = peer
            self._video_enabled = bool(video)
            self._started_at = time.time()
            self._connected_at = 0.0
            self._state = CallState.RINGING if self._direction == "outgoing" else CallState.CONNECTING
            try:
                timeout = int(get_call_policy().get("ring_timeout_sec", 30))
            except (ValueError, TypeError, OverflowError):
                timeout = 30
            self._set_timeout(max(1, min(timeout, 120)) if self._state == CallState.RINGING else 20)
            tok = self.issue_call_token(self._call_id)
            audit_event("call_start", {"call_id": self._call_id, "direction": self._direction, "reason": self._reason})
            self._emit()
            return {"ok": True, "call_id": self._call_id, "call_token": tok, "snapshot": self.snapshot()}

    def accept_call(self, call_id: str | None = None, *, browser=False, sip=False) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot accept call."}
            if self._state not in (CallState.RINGING, CallState.CONNECTING, CallState.DIALING):
                return {"ok": False, "error": f"Cannot accept from state {self._state.value}"}
            if call_id and call_id != self._call_id:
                return {"ok": False, "error": "Call ID mismatch"}
            if browser and self._state != CallState.RINGING:
                return {"ok": False, "error": "Already answered"}
            if sip:
                self._peer = "linphone_1002"
            else:
                self._cancel_channel()
            self._state = CallState.CONNECTING if browser else CallState.ACTIVE
            self._set_timeout(20 if browser else 0)
            if not browser and not self._connected_at:
                self._connected_at = time.time()
            audit_event("call_accept", {"call_id": self._call_id})
            self._emit()
            return {"ok": True, "snapshot": self.snapshot(), "call_token": self.issue_call_token(self._call_id)}

    def connect_sip(self) -> str | None:
        """Only the first answer claims media. Reject overlapping browser/SIP sessions."""
        with self._lock:
            if self._state == CallState.IDLE:
                if not self.start_call("incoming", "Linphone SIP Call", peer="linphone_1002")["ok"]:
                    return None
            elif self._state != CallState.RINGING:
                return None
            return self._call_id if self.accept_call(sip=True)["ok"] else None

    def attach_channel(self, cid: str, channel_id: str) -> None:
        # The user may have answered in a browser or hung up during the ARI request.
        with self._lock:
            if cid == self._call_id and (self._state == CallState.RINGING or self._peer == "linphone_1002"):
                self._channel_id = channel_id
            else:
                self._cancel_channel(channel_id)

    def _cancel_channel(self, channel_id: str = "") -> None:
        if not channel_id:
            channel_id, self._channel_id = self._channel_id, ""
        if channel_id:
            from core.asterisk_bridge import ARI_CLIENT
            threading.Thread(target=ARI_CLIENT.hangup_channel, args=(channel_id,),
                             name="ayat-end-sip", daemon=True).start()

    def reject_call(self, reason: str = "Rejected", *, call_id=None) -> dict[str, Any]:
        with self._lock:
            if call_id and (call_id != self._call_id or self._state != CallState.RINGING):
                return {"ok": False, "error": "No longer ringing"}
            if self._state not in _ACTIVE_STATES:
                return {"ok": False, "error": "No ringing/active call to reject"}
            cid = self._call_id
            self._record_history(CallState.MISSED if self._direction == "outgoing" else CallState.ENDED, reason)
            self._reset_to_idle(CallState.ENDED)
            audit_event("call_reject", {"call_id": cid, "reason": reason})
            return {"ok": True, "snapshot": self.snapshot()}

    def mute(self) -> dict[str, Any]:
        with self._lock:
            if self._state != CallState.ACTIVE:
                return {"ok": False, "error": f"Cannot mute in state {self._state.value}"}
            self._muted = True
            self._state = CallState.MUTED
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def unmute(self) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot unmute."}
            if self._state != CallState.MUTED:
                return {"ok": False, "error": f"Cannot unmute in state {self._state.value}"}
            self._muted = False
            self._state = CallState.ACTIVE
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def hold(self) -> dict[str, Any]:
        with self._lock:
            if self._state not in (CallState.ACTIVE, CallState.MUTED):
                return {"ok": False, "error": f"Cannot hold in state {self._state.value}"}
            self._held = True
            self._state = CallState.ON_HOLD
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot resume call."}
            if self._state != CallState.ON_HOLD:
                return {"ok": False, "error": f"Cannot resume in state {self._state.value}"}
            self._held = False
            self._state = CallState.MUTED if self._muted else CallState.ACTIVE
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def mark_reconnecting(self, call_id=None) -> dict[str, Any]:
        with self._lock:
            if call_id and self._call_id != call_id:
                return {"ok": False, "error": "Call changed"}
            if self._state in (CallState.ACTIVE, CallState.MUTED, CallState.ON_HOLD):
                self._set_timeout(20)
                self._state = CallState.RECONNECTING
                self._emit()
                return {"ok": True, "snapshot": self.snapshot()}
            return {"ok": False, "error": f"Not connected ({self._state.value})"}

    def mark_connected(self, call_id=None) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot mark call connected."}
            if call_id and self._call_id != call_id:
                return {"ok": False, "error": "Call changed"}
            if self._state in (CallState.CONNECTING, CallState.RECONNECTING):
                self._set_timeout(0)
                self._state = (CallState.ON_HOLD if self._held else
                               CallState.MUTED if self._muted else CallState.ACTIVE)
                if not self._connected_at:
                    self._connected_at = time.time()
                self._emit()
                return {"ok": True, "snapshot": self.snapshot()}
            return {"ok": False, "error": f"Cannot mark connected from {self._state.value}"}

    def hang_up(self, reason: str = "Completed", *, call_id=None) -> dict[str, Any]:
        with self._lock:
            if call_id and call_id != self._call_id:
                return {"ok": False, "error": "Call changed"}
            if self._state == CallState.IDLE:
                return {"ok": True, "snapshot": self.snapshot()}
            cid = self._call_id
            self._record_history(CallState.ENDED, reason)
            self._reset_to_idle(CallState.ENDED)
            audit_event("call_hangup", {"call_id": cid, "reason": reason})
            return {"ok": True, "snapshot": self.snapshot()}

    def _set_timeout(self, seconds: int) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
        self._deadline = 0.0
        if seconds:
            self._deadline = time.monotonic() + seconds
            self._timer = threading.Timer(seconds, self.check_timeouts, (self._call_id,))
            self._timer.daemon = True
            self._timer.start()

    def check_timeouts(self, call_id=None) -> bool:
        with self._lock:
            if (call_id and call_id != self._call_id) or not self._deadline or time.monotonic() < self._deadline:
                return False
            ringing = self._state == CallState.RINGING
            final = CallState.MISSED if ringing else CallState.FAILED
            alert = self._missed_alert if not self._connected_at else None
            try:
                self._record_history(final, "Ring timeout" if ringing else "Connection timeout")
            finally:
                self._reset_to_idle(final)
        if alert:
            _push_alert(*alert)
        return True

    def take_alert(self, cid: str) -> tuple[str, str] | None:
        with self._lock:
            if cid != self._call_id:
                return None
            alert, self._missed_alert = self._missed_alert, None
            return alert

    def emergency_stop(self, *, _from_hub: bool = False) -> dict[str, Any]:
        if not _from_hub:
            trigger_emergency_stop("CallManager emergency stop")
        with self._lock:
            if self._state != CallState.IDLE:
                self._record_history(CallState.ENDED, "Emergency stop")
            self._reset_to_idle(CallState.ENDED)
            return {"ok": True, "snapshot": self.snapshot()}

    def request_callback(self, reason: str = "User requested callback") -> dict[str, Any]:
        policy = get_call_policy()
        if not policy.get("allow_callback", True):
            return {"ok": False, "error": "Callbacks disabled in call policy."}
        return self.start_call(direction="outgoing", reason=reason)

    def _reset_to_idle(self, final_state: CallState) -> None:
        self._set_timeout(0)
        self._cancel_channel()
        self._muted = self._held = False
        self._missed_alert = None
        self._state = final_state
        self._emit()
        self._state = CallState.IDLE
        self._call_id = None
        self._connected_at = 0.0
        self._started_at = 0.0
        self._reason = ""
        self._emit()

    def _record_history(self, status: CallState, reason: str, summary: str = "") -> None:
        dur = int(time.time() - self._connected_at) if self._connected_at else 0
        entry = {
            "call_id": self._call_id or f"call-{int(time.time())}",
            "direction": self._direction,
            "status": status.value,
            "reason": self._reason or reason,
            "duration_sec": max(0, dur),
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "summary": summary if get_call_policy().get("transcript_retention") else "",
        }
        hist = list_history()
        hist.insert(0, entry)
        try:
            HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
            HISTORY_FILE.write_text(json.dumps(hist[:200], indent=2), encoding="utf-8")
        except OSError as exc:
            # A full disk must never prevent a hang-up or emergency stop.
            logging.getLogger(__name__).warning("Call history unavailable (%s)", type(exc).__name__)


# ── Policy & History Helpers ──────────────────────────────────────────────────

def get_call_policy() -> dict[str, Any]:
    cfg = dict(DEFAULT_CALL_POLICY)
    try:
        if POLICY_FILE.exists():
            raw = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
    except Exception:
        pass
    return cfg


def save_call_policy(updates: dict[str, Any]) -> dict[str, Any]:
    cfg = get_call_policy()
    for k, v in updates.items():
        if k in DEFAULT_CALL_POLICY:
            cfg[k] = v
    POLICY_FILE.parent.mkdir(parents=True, exist_ok=True)
    POLICY_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    audit_event("call_policy_update", updates)
    return cfg


def list_history() -> list[dict[str, Any]]:
    try:
        if HISTORY_FILE.exists():
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def delete_history_entry(call_id: str) -> bool:
    hist = list_history()
    new_hist = [h for h in hist if h.get("call_id") != call_id]
    if len(new_hist) == len(hist):
        return False
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(new_hist, indent=2), encoding="utf-8")
    return True


def clear_history() -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text("[]", encoding="utf-8")


CALL_MANAGER = CallManager()


def normalize_indian_phone(raw: str) -> str:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    if len(digits) == 10 and digits[0] in "6789":
        return "+91" + digits
    if len(digits) == 12 and digits.startswith("91"):
        return "+" + digits
    cleaned = "".join(ch for ch in str(raw or "") if ch.isdigit() or ch == "+")
    return cleaned


def _push_alert(event_type: str, reason: str) -> dict[str, Any] | None:
    if is_emergency_stopped():
        return None
    try:
        from core.ntfy_notifier import is_ntfy_configured, send_ntfy
        if is_ntfy_configured():
            return send_ntfy(title=f"AYAT · {event_type.replace('_', ' ').title()}",
                             message=reason, priority="urgent" if event_type == "emergencies" else "high")
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}
    return None


def notify_by_call(event_type: str = "verified_alerts", reason: str = "AYAT notification", force: bool = False) -> dict[str, Any]:
    """Initiate an authorized outbound call (LiveKit/Asterisk/Linphone + In-App WS) with ntfy fallback."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active; outbound calls and notifications are blocked."}
    policy = get_call_policy()
    is_emergency = event_type == "emergencies"
    if not force and event_type not in DEFAULT_CALL_POLICY["triggers"]:
        return {"ok": False, "error": "Unknown call trigger."}
    if policy.get("allow_ayat_outbound", True) is not True:
        return {"ok": False, "error": "Outbound AYAT calls disabled."}
    res = CALL_MANAGER.start_call(direction="outgoing", reason=f"[{event_type}] {reason}",
                                  alert=(event_type, reason), manual=force)
    if not res["ok"]:
        return res
    # Return a request acknowledgement, never an audio credential or delivery claim.
    res.pop("call_token", None)
    res["delivery"] = "requested"
    phone = normalize_indian_phone(str(policy.get("default_phone") or ""))
    if phone:
        res["configured_phone"] = phone

    # Attempt Asterisk ARI outbound ring to Linphone (1002) if enabled
    ari_attempted = False
    ari_ok = False
    try:
        from memory.config_manager import load_api_keys
        if load_api_keys().get("asterisk_enabled") is True and CALL_MANAGER.is_ringing(res["call_id"]):
            ari_attempted = True
            from core.asterisk_bridge import ARI_CLIENT
            ari_res = ARI_CLIENT.originate_to_mobile(
                reason=reason, call_id=str(res.get("call_id") or "")
            )
            res["asterisk_ari"] = ari_res
            ari_ok = bool(ari_res.get("ok"))
            if ari_ok and ari_res.get("channel_id"):
                CALL_MANAGER.attach_channel(res["call_id"], ari_res["channel_id"])
    except Exception as exc:
        res["asterisk_ari"] = {"ok": False, "error": str(exc)}

    # Attach LiveKit WebRTC room info if configured (primary zero-SIM internet calling)
    try:
        from core.livekit_calling import get_livekit_status
        lk_st = get_livekit_status()
        res["livekit"] = {"configured": lk_st.get("configured", False), "state": lk_st.get("state")}
    except Exception as exc:
        res["livekit"] = {"configured": False, "error": str(exc)}

    # Automatic ntfy push fallback when Asterisk is offline/failed or emergency
    if (ari_attempted and not ari_ok) or is_emergency:
        alert = CALL_MANAGER.take_alert(res["call_id"])
        if alert:
            fallback = _push_alert(*alert)
            if fallback is not None:
                res["ntfy_fallback"] = fallback
    return res
