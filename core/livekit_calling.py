"""
core/livekit_calling.py — LiveKit WebRTC Personal Calling, Decision Engine & Cryptographic Remote Command Auth.

Lightweight implementation (stdlib HS256 JWT + optional livekit-api) designed for
8 GB i5 Windows PCs: audio-only by default, lazy-loaded, zero mandatory paid infra.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from core.security_hub import audit_event, is_emergency_stopped, is_permitted
from memory.config_manager import load_api_keys

from core.paths import data_dir

BASE_DIR = data_dir()
DEVICES_FILE = BASE_DIR / "memory" / "paired_devices.json"
_lock = threading.RLock()
_recent_decisions: dict[str, float] = {}
_used_nonces: dict[str, float] = {}
_call_timestamps: list[float] = []
_approval_tickets: dict[str, dict[str, Any]] = {}

# Strict remote command allowlist: command -> {params, required, permission, requires_approval}
REMOTE_COMMAND_ALLOWLIST: dict[str, dict[str, Any]] = {
    "local_news": {"params": {"city": str}, "required": (), "permission": None, "requires_approval": False},
    "weather": {"params": {"city": str}, "required": (), "permission": None, "requires_approval": False},
    "status": {"params": {}, "required": (), "permission": None, "requires_approval": False},
    "task_progress": {"params": {}, "required": (), "permission": None, "requires_approval": False},
    "reminders_list": {"params": {}, "required": (), "permission": None, "requires_approval": False},
    "send_email": {"params": {"to": str, "subject": str, "body": str}, "required": ("to", "subject", "body"), "permission": None, "requires_approval": True},
    "send_message": {"params": {"to": str, "text": str}, "required": ("to", "text"), "permission": None, "requires_approval": True},
    "delete_file": {"params": {"path": str}, "required": ("path",), "permission": "file_control_enabled", "requires_approval": True},
    "git_push": {"params": {"branch": str}, "required": ("branch",), "permission": None, "requires_approval": True},
    "post_social": {"params": {"platform": str, "text": str}, "required": ("platform", "text"), "permission": None, "requires_approval": True},
    "shutdown": {"params": {}, "required": (), "permission": None, "requires_approval": True},
    "restart": {"params": {}, "required": (), "permission": None, "requires_approval": True},
}

CONSEQUENTIAL_COMMANDS = frozenset(k for k, v in REMOTE_COMMAND_ALLOWLIST.items() if v["requires_approval"])


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _args_hash(command: str, args: dict[str, Any] | None) -> str:
    canonical = json.dumps({"command": command, "args": args or {}}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _load_devices() -> dict[str, dict[str, Any]]:
    with _lock:
        if not DEVICES_FILE.exists():
            return {}
        try:
            raw = json.loads(DEVICES_FILE.read_text(encoding="utf-8"))
            return raw if isinstance(raw, dict) else {}
        except Exception:
            return {}


def _save_devices(devs: dict[str, dict[str, Any]]) -> None:
    with _lock:
        DEVICES_FILE.parent.mkdir(parents=True, exist_ok=True)
        DEVICES_FILE.write_text(json.dumps(devs, indent=2), encoding="utf-8")


def get_livekit_config() -> dict[str, str]:
    cfg = load_api_keys()
    return {
        "url": str(cfg.get("livekit_url") or os.environ.get("LIVEKIT_URL") or "").strip(),
        "api_key": str(cfg.get("livekit_api_key") or os.environ.get("LIVEKIT_API_KEY") or "").strip(),
        "api_secret": str(cfg.get("livekit_api_secret") or os.environ.get("LIVEKIT_API_SECRET") or "").strip(),
    }


def get_livekit_status() -> dict[str, Any]:
    lk = get_livekit_config()
    configured = bool(lk["url"] and lk["api_key"] and lk["api_secret"])
    devs = _load_devices()
    active_devs = [d for d in devs.values() if not d.get("revoked")]
    if not configured:
        return {
            "ok": False,
            "configured": False,
            "state": "NOT CONFIGURED",
            "detail": "Set livekit_url, livekit_api_key, livekit_api_secret in config/api_keys.json or env.",
            "paired_devices": len(active_devs),
            "recording_enabled": False,
        }
    return {
        "ok": True,
        "configured": True,
        "state": "CONFIGURED",
        "url": lk["url"],
        "paired_devices": len(active_devs),
        "recording_enabled": False,
    }


def pair_mobile_device(device_name: str, platform: str = "android") -> dict[str, Any]:
    """Pair an Android/iOS/browser mobile companion with AYAT using a revocable secret."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active."}
    dev_id = f"dev-{secrets.token_hex(6)}"
    dev_secret = secrets.token_urlsafe(32)
    rec = {
        "device_id": dev_id,
        "name": str(device_name or "Mobile").strip()[:64],
        "platform": str(platform or "android").strip().lower(),
        "secret_sha256": hashlib.sha256(dev_secret.encode("utf-8")).hexdigest(),
        "paired_at": int(time.time()),
        "revoked": False,
    }
    devs = _load_devices()
    devs[dev_id] = rec
    _save_devices(devs)
    audit_event("livekit_device_paired", {"device_id": dev_id, "platform": rec["platform"]})
    return {"ok": True, "device_id": dev_id, "device_secret": dev_secret, "name": rec["name"], "platform": rec["platform"]}


def revoke_mobile_device(device_id: str) -> dict[str, Any]:
    devs = _load_devices()
    if device_id not in devs:
        return {"ok": False, "error": "Device not found"}
    devs[device_id]["revoked"] = True
    devs[device_id]["revoked_at"] = int(time.time())
    _save_devices(devs)
    audit_event("livekit_device_revoked", {"device_id": device_id})
    return {"ok": True, "device_id": device_id, "revoked": True}


def verify_device_identity(device_id: str, device_secret: str) -> tuple[bool, str]:
    """Cryptographically verify paired device possession of secret and non-revoked status."""
    if not device_id or not device_secret:
        return False, "Missing device_id or device_secret proof."
    dev = _load_devices().get(device_id)
    if not dev or dev.get("revoked"):
        return False, "Unauthorized or revoked device."
    expected = str(dev.get("secret_sha256") or "")
    provided = hashlib.sha256(device_secret.encode("utf-8")).hexdigest()
    if not expected or not hmac.compare_digest(expected, provided):
        return False, "Invalid device authentication credential."
    return True, ""


def create_approval_ticket(device_id: str, command: str, args: dict[str, Any] | None = None, ttl_sec: int = 120) -> dict[str, Any]:
    """Issue a server-side, one-time approval ticket bound to exact (device_id, command, args)."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active."}
    cmd = (command or "").strip().lower()
    if cmd not in REMOTE_COMMAND_ALLOWLIST:
        return {"ok": False, "error": f"Command '{cmd}' is not in allowlist."}
    tid = f"apr-{secrets.token_urlsafe(16)}"
    ah = _args_hash(cmd, args)
    with _lock:
        _approval_tickets[tid] = {
            "device_id": device_id,
            "command": cmd,
            "args_hash": ah,
            "expires_at": time.monotonic() + max(15, min(int(ttl_sec), 600)),
            "used": False,
        }
    audit_event("approval_ticket_issued", {"device_id": device_id, "command": cmd, "ticket_id": tid[:12]})
    return {"ok": True, "ticket_id": tid, "command": cmd, "ttl_sec": ttl_sec}


def _consume_approval_ticket(ticket_id: str, device_id: str, command: str, args: dict[str, Any] | None) -> bool:
    if not ticket_id:
        return False
    ah = _args_hash(command, args)
    now = time.monotonic()
    with _lock:
        t = _approval_tickets.get(ticket_id)
        if not t or t.get("used") or now > float(t.get("expires_at", 0)):
            return False
        if not hmac.compare_digest(str(t["device_id"]), device_id):
            return False
        if not hmac.compare_digest(str(t["command"]), command):
            return False
        if not hmac.compare_digest(str(t["args_hash"]), ah):
            return False
        t["used"] = True
        return True


def _sign_livekit_jwt(api_key: str, api_secret: str, identity: str, room: str, ttl_sec: int = 300) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "exp": now + max(60, min(int(ttl_sec), 3600)),
        "iss": api_key,
        "nbf": now - 5,
        "sub": identity,
        "video": {
            "roomJoin": True,
            "room": room,
            "canPublish": True,
            "canSubscribe": True,
            "canPublishData": True,
        },
    }
    seg1 = _b64u(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    seg2 = _b64u(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{seg1}.{seg2}".encode("ascii")
    sig = hmac.new(api_secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{seg1}.{seg2}.{_b64u(sig)}"


def issue_livekit_token(device_id: str, room_name: str = "", *, device_secret: str = "", ttl_sec: int = 300) -> dict[str, Any]:
    """Issue a short-lived LiveKit room token after cryptographic device authentication."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active."}
    ok, err = verify_device_identity(device_id, device_secret)
    if not ok:
        audit_event("livekit_unauthorized_token_req", {"device_id": device_id, "reason": err})
        return {"ok": False, "error": err}
    lk = get_livekit_config()
    if not (lk["url"] and lk["api_key"] and lk["api_secret"]):
        return {"ok": False, "state": "NOT CONFIGURED", "error": "LiveKit credentials not configured."}
    room = room_name.strip() or f"ayat-call-{secrets.token_hex(4)}"
    token = _sign_livekit_jwt(lk["api_key"], lk["api_secret"], device_id, room, ttl_sec=ttl_sec)
    audit_event("livekit_token_issued", {"device_id": device_id, "room": room, "ttl_sec": ttl_sec})
    return {"ok": True, "url": lk["url"], "room": room, "token": token, "ttl_sec": ttl_sec, "audio_only": True}


def verify_remote_command(
    device_id: str,
    nonce: str,
    command: str,
    *,
    device_secret: str = "",
    args: dict[str, Any] | None = None,
    approval_ticket: str = "",
) -> dict[str, Any]:
    """Authorize a remote command using device auth, replay nonce, strict allowlist, schema & server-side approval."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active; remote commands disabled."}
    ok, err = verify_device_identity(device_id, device_secret)
    if not ok:
        audit_event("remote_cmd_denied", {"device_id": device_id, "command": command, "reason": err})
        return {"ok": False, "error": err}
    if not nonce or len(nonce) < 8:
        return {"ok": False, "error": "Missing or invalid replay nonce."}

    now = time.monotonic()
    with _lock:
        expired = [k for k, ts in _used_nonces.items() if now - ts > 600.0]
        for k in expired:
            _used_nonces.pop(k, None)
        nkey = f"{device_id}:{nonce}"
        if nkey in _used_nonces:
            return {"ok": False, "error": "Replay detected: nonce already used."}
        _used_nonces[nkey] = now

    cmd = (command or "").strip().lower()
    spec = REMOTE_COMMAND_ALLOWLIST.get(cmd)
    if spec is None:
        audit_event("remote_cmd_denied", {"device_id": device_id, "command": cmd, "reason": "not_in_allowlist"})
        return {"ok": False, "error": f"Command '{cmd}' is not in the remote command allowlist."}

    payload = dict(args or {})
    allowed_params: dict[str, type] = spec["params"]
    for k, v in payload.items():
        if k not in allowed_params:
            return {"ok": False, "error": f"Unexpected parameter '{k}' for '{cmd}'."}
        if not isinstance(v, allowed_params[k]):
            return {"ok": False, "error": f"Invalid type for parameter '{k}' on '{cmd}'."}
    for req_k in spec["required"]:
        if req_k not in payload:
            return {"ok": False, "error": f"Missing required parameter '{req_k}' for '{cmd}'."}

    perm_key = spec.get("permission")
    if perm_key and not is_permitted(perm_key):
        return {"ok": False, "error": f"Permission '{perm_key}' is disabled."}

    if spec["requires_approval"]:
        if not _consume_approval_ticket(approval_ticket, device_id, cmd, payload):
            return {"ok": False, "requires_approval": True, "error": f"Valid server-side approval ticket required for '{cmd}'."}

    audit_event("remote_cmd_authorized", {"device_id": device_id, "command": cmd})
    return {"ok": True, "device_id": device_id, "command": cmd, "args": payload}


def evaluate_proactive_call(
    priority: str,
    event_type: str,
    summary: str,
    *,
    verified: bool = True,
    record_call: bool = True,
) -> dict[str, Any]:
    """Decide whether AYAT should call (P0/P1), notify (P2), or defer to briefing (P3)."""
    if is_emergency_stopped():
        return {"action": "blocked", "reason": "Emergency stop is active."}

    from core.call_manager import get_call_policy
    policy = get_call_policy()
    if not policy.get("allow_ayat_outbound", True):
        return {"action": "notify", "priority": priority, "reason": "Outbound AYAT calls disabled by user policy."}

    prio = (priority or "P2").strip().upper()
    if not verified and prio == "P0":
        prio = "P2"

    triggers = policy.get("triggers") or {}
    if event_type in triggers and not triggers.get(event_type):
        return {"action": "notify", "priority": prio, "reason": f"Trigger '{event_type}' disabled by user policy."}

    dedup_key = hashlib.sha256(f"{event_type}:{summary}".encode("utf-8")).hexdigest()[:16]
    now = time.monotonic()
    with _lock:
        prev = _recent_decisions.get(dedup_key)
        if prev and now - prev < 900.0:
            return {"action": "suppressed_duplicate", "priority": prio}
        _recent_decisions[dedup_key] = now

        # Sliding 1-hour max_calls_per_hour cap
        cutoff = now - 3600.0
        _call_timestamps[:] = [t for t in _call_timestamps if t > cutoff]
        max_per_hr = max(0, int(policy.get("max_calls_per_hour", 4)))

    hour = time.localtime().tm_hour
    qs = int(policy.get("quiet_start_hour", 23))
    qe = int(policy.get("quiet_end_hour", 7))
    in_quiet = (hour >= qs or hour < qe) if qs > qe else (qs <= hour < qe)

    if prio in ("P0", "P1"):
        if in_quiet and prio != "P0":
            return {"action": "notify", "priority": prio, "reason": "Deferred call during quiet hours."}
        with _lock:
            if len(_call_timestamps) >= max_per_hr:
                return {"action": "notify", "priority": prio, "reason": f"Hourly call limit reached ({max_per_hr}/hr)."}
            if record_call:
                _call_timestamps.append(now)
        return {"action": "call", "priority": prio, "event_type": event_type, "summary": summary}
    if prio == "P2":
        return {"action": "notify", "priority": "P2", "event_type": event_type, "summary": summary}
    return {"action": "defer_briefing", "priority": "P3", "event_type": event_type, "summary": summary}
