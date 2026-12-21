"""
core/livekit_calling.py — LiveKit WebRTC Personal Calling, Decision Engine & Remote Command Auth.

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

from core.security_hub import audit_event, is_emergency_stopped
from memory.config_manager import load_api_keys

BASE_DIR = Path(__file__).resolve().parent.parent
DEVICES_FILE = BASE_DIR / "memory" / "paired_devices.json"
_lock = threading.RLock()
_recent_decisions: dict[str, float] = {}
_used_nonces: dict[str, float] = {}

CONSEQUENTIAL_COMMANDS = frozenset({
    "send_email", "send_message", "delete_file", "run_shell", "shutdown", "restart", "git_push", "post_social"
})


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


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
    """Pair an Android/iOS/browser mobile companion with AYAT."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active."}
    dev_id = f"dev-{secrets.token_hex(6)}"
    dev_secret = secrets.token_urlsafe(24)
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


def issue_livekit_token(device_id: str, room_name: str = "", ttl_sec: int = 300) -> dict[str, Any]:
    """Issue a short-lived LiveKit room token for an authorized, non-revoked device."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active."}
    devs = _load_devices()
    dev = devs.get(device_id)
    if not dev or dev.get("revoked"):
        audit_event("livekit_unauthorized_token_req", {"device_id": device_id})
        return {"ok": False, "error": "Unauthorized or revoked device."}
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
    approved: bool = False,
) -> dict[str, Any]:
    """Authorize a remote command from a paired device with replay and approval checks."""
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active; remote commands disabled."}
    devs = _load_devices()
    dev = devs.get(device_id)
    if not dev or dev.get("revoked"):
        audit_event("remote_cmd_denied", {"device_id": device_id, "command": command, "reason": "unauthorized"})
        return {"ok": False, "error": "Unauthorized or revoked device."}
    if not nonce or len(nonce) < 8:
        return {"ok": False, "error": "Missing or invalid replay nonce."}
    now = time.monotonic()
    with _lock:
        # Prune old nonces (> 10 min)
        expired = [k for k, ts in _used_nonces.items() if now - ts > 600.0]
        for k in expired:
            _used_nonces.pop(k, None)
        nkey = f"{device_id}:{nonce}"
        if nkey in _used_nonces:
            return {"ok": False, "error": "Replay detected: nonce already used."}
        _used_nonces[nkey] = now

    cmd = (command or "").strip().lower()
    if cmd in CONSEQUENTIAL_COMMANDS and not approved:
        return {"ok": False, "requires_approval": True, "error": f"Explicit approval required for '{cmd}'."}
    audit_event("remote_cmd_authorized", {"device_id": device_id, "command": cmd})
    return {"ok": True, "device_id": device_id, "command": cmd}


def evaluate_proactive_call(
    priority: str,
    event_type: str,
    summary: str,
    *,
    verified: bool = True,
) -> dict[str, Any]:
    """Decide whether AYAT should call (P0/P1), notify (P2), or defer to briefing (P3)."""
    if is_emergency_stopped():
        return {"action": "blocked", "reason": "Emergency stop is active."}
    prio = (priority or "P2").strip().upper()
    if not verified and prio == "P0":
        # Never treat unverified news as an emergency
        prio = "P2"

    dedup_key = hashlib.sha256(f"{event_type}:{summary}".encode("utf-8")).hexdigest()[:16]
    now = time.monotonic()
    with _lock:
        prev = _recent_decisions.get(dedup_key)
        if prev and now - prev < 900.0:
            return {"action": "suppressed_duplicate", "priority": prio}
        _recent_decisions[dedup_key] = now

    from core.call_manager import get_call_policy
    policy = get_call_policy()
    hour = time.localtime().tm_hour
    qs = int(policy.get("quiet_start_hour", 23))
    qe = int(policy.get("quiet_end_hour", 7))
    in_quiet = (hour >= qs or hour < qe) if qs > qe else (qs <= hour < qe)

    if prio == "P0":
        return {"action": "call", "priority": "P0", "event_type": event_type, "summary": summary}
    if prio == "P1":
        if in_quiet:
            return {"action": "notify", "priority": "P1", "reason": "Deferred call during quiet hours"}
        triggers = policy.get("triggers") or {}
        if event_type in triggers and not triggers.get(event_type):
            return {"action": "notify", "priority": "P1", "reason": f"Trigger '{event_type}' disabled"}
        return {"action": "call", "priority": "P1", "event_type": event_type, "summary": summary}
    if prio == "P2":
        return {"action": "notify", "priority": "P2", "event_type": event_type, "summary": summary}
    return {"action": "defer_briefing", "priority": "P3", "event_type": event_type, "summary": summary}
