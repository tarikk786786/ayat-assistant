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
        self._ring_started_at: float = 0.0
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
                "muted": self._state == CallState.MUTED,
                "on_hold": self._state == CallState.ON_HOLD,
            }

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
    ) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; calls are blocked."}
            if not is_permitted("mic_enabled") and direction == "incoming":
                return {"ok": False, "error": "Microphone is disabled in Security & Permissions."}
            if self._state in _ACTIVE_STATES:
                return {"ok": False, "error": f"Call already in progress ({self._state.value})."}

            self._call_id = f"call-{secrets.token_hex(6)}"
            self._direction = "outgoing" if direction == "outgoing" else "incoming"
            self._reason = reason.strip() or "Voice call"
            self._peer = peer
            self._video_enabled = bool(video)
            self._started_at = time.time()
            self._connected_at = 0.0
            self._ring_started_at = time.time()
            self._state = CallState.RINGING if self._direction == "outgoing" else CallState.CONNECTING
            tok = self.issue_call_token(self._call_id)
            audit_event("call_start", {"call_id": self._call_id, "direction": self._direction, "reason": self._reason})
            self._emit()
            return {"ok": True, "call_id": self._call_id, "call_token": tok, "snapshot": self.snapshot()}

    def accept_call(self, call_id: str | None = None) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot accept call."}
            if self._state not in (CallState.RINGING, CallState.CONNECTING, CallState.DIALING):
                return {"ok": False, "error": f"Cannot accept from state {self._state.value}"}
            if call_id and call_id != self._call_id:
                return {"ok": False, "error": "Call ID mismatch"}
            self._state = CallState.ACTIVE
            if not self._connected_at:
                self._connected_at = time.time()
            audit_event("call_accept", {"call_id": self._call_id})
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def reject_call(self, reason: str = "Rejected") -> dict[str, Any]:
        with self._lock:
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
            self._state = CallState.MUTED
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def unmute(self) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot unmute."}
            if self._state != CallState.MUTED:
                return {"ok": False, "error": f"Cannot unmute in state {self._state.value}"}
            self._state = CallState.ACTIVE
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def hold(self) -> dict[str, Any]:
        with self._lock:
            if self._state not in (CallState.ACTIVE, CallState.MUTED):
                return {"ok": False, "error": f"Cannot hold in state {self._state.value}"}
            self._state = CallState.ON_HOLD
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def resume(self) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot resume call."}
            if self._state != CallState.ON_HOLD:
                return {"ok": False, "error": f"Cannot resume in state {self._state.value}"}
            self._state = CallState.ACTIVE
            self._emit()
            return {"ok": True, "snapshot": self.snapshot()}

    def mark_reconnecting(self) -> dict[str, Any]:
        with self._lock:
            if self._state in (CallState.ACTIVE, CallState.MUTED, CallState.ON_HOLD):
                self._state = CallState.RECONNECTING
                self._emit()
                return {"ok": True, "snapshot": self.snapshot()}
            return {"ok": False, "error": f"Not connected ({self._state.value})"}

    def mark_connected(self) -> dict[str, Any]:
        with self._lock:
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop is active; cannot mark call connected."}
            if self._state in (CallState.CONNECTING, CallState.RECONNECTING, CallState.RINGING):
                self._state = CallState.ACTIVE
                if not self._connected_at:
                    self._connected_at = time.time()
                self._emit()
                return {"ok": True, "snapshot": self.snapshot()}
            return {"ok": False, "error": f"Cannot mark connected from {self._state.value}"}

    def hang_up(self, reason: str = "Completed") -> dict[str, Any]:
        with self._lock:
            if self._state == CallState.IDLE:
                return {"ok": True, "snapshot": self.snapshot()}
            cid = self._call_id
            self._record_history(CallState.ENDED, reason)
            self._reset_to_idle(CallState.ENDED)
            audit_event("call_hangup", {"call_id": cid, "reason": reason})
            return {"ok": True, "snapshot": self.snapshot()}

    def check_timeouts(self) -> bool:
        with self._lock:
            if self._state == CallState.RINGING:
                policy = get_call_policy()
                if time.time() - self._ring_started_at > int(policy.get("ring_timeout_sec", 30)):
                    self._record_history(CallState.MISSED, "Ring timeout")
                    self._reset_to_idle(CallState.MISSED)
                    return True
            return False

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
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.write_text(json.dumps(hist[:200], indent=2), encoding="utf-8")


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


def notify_by_call(event_type: str = "verified_alerts", reason: str = "AYAT notification", force: bool = False) -> dict[str, Any]:
    """Initiate an authorized outbound call (LiveKit/Asterisk/Linphone + In-App WS) with ntfy fallback."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active; outbound calls and notifications are blocked."}
    policy = get_call_policy()
    is_emergency = event_type == "emergencies"
    if not force and not is_emergency:
        if not policy.get("allow_ayat_outbound", True):
            return {"ok": False, "error": "Outbound AYAT notification calls disabled in call policy."}
        triggers = policy.get("triggers") or {}
        if event_type in triggers and not triggers.get(event_type):
            return {"ok": False, "error": f"Trigger '{event_type}' is disabled in call policy."}
    res = CALL_MANAGER.start_call(direction="outgoing", reason=f"[{event_type}] {reason}")
    phone = normalize_indian_phone(str(policy.get("default_phone") or ""))
    if phone:
        res["configured_phone"] = phone

    # Attempt Asterisk ARI outbound ring to Linphone (1002) if enabled
    ari_attempted = False
    ari_ok = False
    try:
        from memory.config_manager import load_api_keys
        if load_api_keys().get("asterisk_enabled"):
            ari_attempted = True
            from core.asterisk_bridge import ARI_CLIENT
            ari_res = ARI_CLIENT.originate_to_mobile(
                reason=reason, call_id=str(res.get("call_id") or "")
            )
            res["asterisk_ari"] = ari_res
            ari_ok = bool(ari_res.get("ok"))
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
    if (ari_attempted and not ari_ok) or is_emergency or not res.get("ok"):
        try:
            from core.ntfy_notifier import is_ntfy_configured, send_ntfy
            if is_ntfy_configured():
                res["ntfy_fallback"] = send_ntfy(
                    title=f"AYAT · {event_type.replace('_', ' ').title()}",
                    message=reason,
                    priority="urgent" if is_emergency else "high",
                )
        except Exception as exc:
            res["ntfy_fallback"] = {"ok": False, "error": str(exc)}
    return res
