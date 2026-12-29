"""Read-only Ed25519 local device status protocol (ayat.device.v1).

Wire-compatible with AYAT-Rev30-Windows-x64 `virtual/device-protocol.mjs` and
`virtual/device-hub.mjs`. Grants zero owner/agent/tool scopes; strictly exposes
read-only readiness status with dual wall-clock + monotonic deadlines, replay
counters, rate spacing, and explicit revocation.
"""
from __future__ import annotations

import base64
import json
import math
import re
import secrets
import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

from core.security_hub import audit_event

DEVICE_PROTOCOL = "ayat.device.v1"
DEVICE_SCOPE = "controller.status"
DEVICE_CONSENT_HEADER = "local-status-only"
MAX_SESSIONS = 8
PROOF_DEADLINE_S = 120.0
MAX_LIFETIME_S = 30 * 60.0
MIN_SPACING_S = 0.5
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_ED25519_SPKI_BYTES = 44
_ED25519_SIG_BYTES = 64


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode_exact(value: Any, expected_len: int) -> bytes:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > math.ceil(expected_len * 4 / 3)
        or not _B64URL_RE.match(value)
    ):
        raise ValueError("Invalid canonical base64url encoding.")
    pad = "=" * ((4 - (len(value) % 4)) % 4)
    try:
        raw = base64.urlsafe_b64decode(value + pad)
    except Exception as exc:
        raise ValueError("Invalid canonical base64url encoding.") from exc
    if len(raw) != expected_len or _b64url_encode(raw) != value:
        raise ValueError("Invalid canonical base64url length or padding.")
    return raw


def status_message(device_id: str, challenge: str, counter: int) -> bytes:
    """Canonical UTF-8 payload signed by `ayat.device.v1` clients."""
    return json.dumps(
        [DEVICE_PROTOCOL, device_id, challenge, counter, DEVICE_SCOPE],
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


@dataclass
class _Session:
    device_id: str
    label: str
    public_key_b64: str
    public_key: Any
    challenge: str
    owner_tag: str
    created_wall: float
    created_mono: float
    proof_deadline_wall: float
    proof_deadline_mono: float
    expires_wall: float
    expires_mono: float
    verified: bool = False
    counter: int = 0
    last_seen_mono: float = -1.0


class DeviceStatusHub:
    """In-memory bounded hub for read-only Ed25519 device status clients."""

    def __init__(self, *, wall_fn=time.time, mono_fn=time.monotonic):
        self._wall = wall_fn
        self._mono = mono_fn
        self._lock = threading.RLock()
        self._sessions: dict[str, _Session] = {}

    def _expired(self, s: _Session, wall: float, mono: float) -> bool:
        if wall >= s.expires_wall or mono >= s.expires_mono:
            return True
        if not s.verified and (wall >= s.proof_deadline_wall or mono >= s.proof_deadline_mono):
            return True
        return False

    def _prune(self, wall: float, mono: float) -> None:
        dead = [k for k, s in self._sessions.items() if self._expired(s, wall, mono)]
        for k in dead:
            self._sessions.pop(k, None)

    def pair(self, label: str, public_key_b64: str, *, owner_tag: str = "owner") -> dict[str, Any]:
        with self._lock:
            wall = self._wall()
            mono = self._mono()
            self._prune(wall, mono)

            clean_label = str(label or "").strip()
            if not (1 <= len(clean_label) <= 64) or any(ord(c) < 32 for c in clean_label):
                return {"ok": False, "code": 400, "error": "Device label must be 1-64 printable characters."}

            try:
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
                from cryptography.hazmat.primitives.serialization import load_der_public_key
                spki = _b64url_decode_exact(public_key_b64, _ED25519_SPKI_BYTES)
                pub = load_der_public_key(spki)
                if not isinstance(pub, Ed25519PublicKey):
                    raise ValueError("Ed25519 SPKI key required.")
            except Exception:
                return {"ok": False, "code": 400, "error": "Invalid canonical base64url Ed25519 DER SPKI public key (44 bytes)."}

            if len(self._sessions) >= MAX_SESSIONS:
                return {"ok": False, "code": 429, "error": "Maximum 8 device status sessions reached."}
            if any(s.public_key_b64 == public_key_b64 for s in self._sessions.values()):
                return {"ok": False, "code": 409, "error": "Public key is already paired."}

            dev_id = str(uuid.uuid4())
            challenge = _b64url_encode(secrets.token_bytes(24))
            sess = _Session(
                device_id=dev_id,
                label=clean_label,
                public_key_b64=public_key_b64,
                public_key=pub,
                challenge=challenge,
                owner_tag=owner_tag,
                created_wall=wall,
                created_mono=mono,
                proof_deadline_wall=wall + PROOF_DEADLINE_S,
                proof_deadline_mono=mono + PROOF_DEADLINE_S,
                expires_wall=wall + MAX_LIFETIME_S,
                expires_mono=mono + MAX_LIFETIME_S,
            )
            self._sessions[dev_id] = sess
            audit_event("device_v1_pair", {"id": dev_id[:8]})
            return {
                "ok": True,
                "protocol": DEVICE_PROTOCOL,
                "id": dev_id,
                "challenge": challenge,
                "scope": DEVICE_SCOPE,
                "proofDeadlineMs": int(sess.proof_deadline_wall * 1000),
                "expiresAtMs": int(sess.expires_wall * 1000),
            }

    def check_status(
        self,
        device_id: str,
        counter: Any,
        signature_b64: str,
        *,
        ready: bool = True,
        emergency_stopped: bool = False,
    ) -> dict[str, Any]:
        with self._lock:
            wall = self._wall()
            mono = self._mono()
            self._prune(wall, mono)

            sess = self._sessions.get(str(device_id or ""))
            if sess is None:
                return {"ok": False, "code": 403, "error": "Unknown or expired device session."}
            if type(counter) is not int or counter <= sess.counter or counter > (2**53 - 1):
                return {"ok": False, "code": 403, "error": "Replay or invalid counter."}
            if sess.last_seen_mono >= 0 and (mono - sess.last_seen_mono) < MIN_SPACING_S:
                return {"ok": False, "code": 429, "error": "Status poll rate limit (500 ms minimum)."}

            try:
                sig = _b64url_decode_exact(signature_b64, _ED25519_SIG_BYTES)
                sess.public_key.verify(sig, status_message(sess.device_id, sess.challenge, counter))
            except (ValueError, Exception) as exc:
                if type(exc).__name__ not in ("ValueError", "InvalidSignature"):
                    raise
                return {"ok": False, "code": 403, "error": "Invalid device signature."}

            first_proof = not sess.verified
            sess.verified = True
            sess.counter = counter
            sess.last_seen_mono = mono
            if first_proof:
                audit_event("device_v1_verified", {"id": sess.device_id[:8]})

            return {
                "ok": True,
                "protocol": DEVICE_PROTOCOL,
                "scope": DEVICE_SCOPE,
                "ready": bool(ready and not emergency_stopped),
                "emergencyStopped": bool(emergency_stopped),
                "counter": sess.counter,
                "expiresAtMs": int(sess.expires_wall * 1000),
                "productionCertified": False,
            }

    def revoke(self, device_id: str, *, owner_tag: str | None = None) -> dict[str, Any]:
        with self._lock:
            sess = self._sessions.get(str(device_id or ""))
            if sess is None:
                return {"ok": False, "code": 404, "error": "Device session not found."}
            if owner_tag is not None and sess.owner_tag != owner_tag:
                return {"ok": False, "code": 403, "error": "Only the pairing owner may revoke this session."}
            self._sessions.pop(sess.device_id, None)
            audit_event("device_v1_revoke", {"id": sess.device_id[:8]})
            return {"ok": True, "id": sess.device_id, "revoked": True}

    def clear_all(self, reason: str = "reset") -> int:
        with self._lock:
            count = len(self._sessions)
            self._sessions.clear()
            if count:
                audit_event("device_v1_clear_all", {"count": count, "reason": reason})
            return count

    def list_sessions(self) -> list[dict[str, Any]]:
        with self._lock:
            wall = self._wall()
            mono = self._mono()
            self._prune(wall, mono)
            return [
                {
                    "id": s.device_id,
                    "label": s.label,
                    "scope": DEVICE_SCOPE,
                    "state": "KEY_VERIFIED" if s.verified else "AWAITING_KEY_PROOF",
                    "counter": s.counter,
                    "expiresAtMs": int(s.expires_wall * 1000),
                }
                for s in self._sessions.values()
            ]


DEVICE_STATUS_HUB = DeviceStatusHub()
