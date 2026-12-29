"""Native Indian female voice routing, Bluetooth recovery & streaming chunk policy.

Integrated from AYAT-1 Rev30/Rev31 into the authoritative native Python/PyQt6
AYAT desktop app. Enforces exact female voice selection for hi-IN, ur-IN,
hinglish, and en-IN without silent male or robotic fallback.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

VOICE_LOCALES = ("hi-IN", "ur-IN", "hinglish", "en-IN")


def resolve_voice_route(
    locale: str,
    installed_female_voices: list[dict[str, Any]] | None = None,
    *,
    neural_cloud_authorized: bool = False,
    text_reply_consent: bool = False,
) -> dict[str, Any]:
    if locale not in VOICE_LOCALES:
        return {"state": "BLOCKED_UNSUPPORTED_LOCALE", "mode": "none", "voice": None, "spoken": False}
    target = "hi-IN" if locale == "hinglish" else locale
    exact = [
        v for v in (installed_female_voices or [])
        if isinstance(v, dict) and v.get("gender") == "Female" and v.get("locale") == target and v.get("name")
    ]
    if exact:
        return {
            "state": "READY_LOCAL_FEMALE_VOICE",
            "mode": "local_sapi_female",
            "locale": target,
            "voice": str(exact[0]["name"]),
            "spoken": True,
            "fallback": "none",
        }
    if neural_cloud_authorized:
        return {
            "state": "READY_AUTHORIZED_NEURAL_CLOUD",
            "mode": "authorized_cloud_female",
            "locale": target,
            "voice": None,
            "spoken": True,
            "fallback": "explicit_neural_only",
        }
    if text_reply_consent:
        return {
            "state": "TEXT_REPLY_ONLY_CONSENTED",
            "mode": "text_only",
            "locale": target,
            "voice": None,
            "spoken": False,
            "reason": "NO_EXACT_FEMALE_LOCAL_VOICE",
        }
    return {
        "state": "BLOCKED_NO_EXACT_FEMALE_VOICE",
        "mode": "blocked",
        "locale": target,
        "voice": None,
        "spoken": False,
        "reason": "INSTALL_FEMALE_VOICE_OR_CONSENT_TEXT_REPLY",
    }


@dataclass
class AudioDeviceRecovery:
    """Bounded Bluetooth / microphone / speaker disconnect recovery state machine."""

    max_retries: int = 3
    cooldown_s: float = 1.0
    _clock: Any = time.monotonic
    state: str = "IDLE"
    device_id: str | None = None
    retries: int = 0
    next_retry_at: float = 0.0
    last_error: str = ""

    def select(self, device_id: str) -> dict[str, Any]:
        clean = str(device_id or "").strip()
        if not clean:
            raise ValueError("Device ID required.")
        self.device_id = clean
        self.state = "SELECTED"
        self.retries = 0
        self.next_retry_at = 0.0
        self.last_error = ""
        return self.status()

    def on_disconnect(self, reason: str = "DEVICE_LOST") -> dict[str, Any]:
        self.last_error = str(reason or "DEVICE_LOST")
        if self.retries >= self.max_retries:
            self.state = "BLOCKED_DEVICE_LOST"
            return self.status()
        self.retries += 1
        self.state = "RECOVERING"
        self.next_retry_at = self._clock() + self.cooldown_s * self.retries
        return self.status()

    def can_retry(self) -> bool:
        return self.state == "RECOVERING" and self._clock() >= self.next_retry_at

    def on_recovered(self) -> dict[str, Any]:
        self.state = "SELECTED"
        self.retries = 0
        self.next_retry_at = 0.0
        self.last_error = ""
        return self.status()

    def status(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "device_id": self.device_id,
            "retries": self.retries,
            "max_retries": self.max_retries,
            "next_retry_at": self.next_retry_at,
            "last_error": self.last_error,
        }


def split_speech_chunks(text: str, max_chars: int = 240) -> list[str]:
    """Split streaming replies into TTS-safe sentence chunks without breaking boundaries."""
    if not isinstance(text, str) or not text.strip():
        return []
    rest = text.strip()
    chunks: list[str] = []
    delimiters = ".!?\u0964\u06d4"
    while rest:
        if len(rest) <= max_chars:
            chunks.append(rest)
            break
        window = rest[:max_chars]
        cut = -1
        for i in range(len(window) - 1, -1, -1):
            if window[i] in delimiters:
                cut = i + 1
                break
        if cut < 40:
            sp = window.rfind(" ")
            cut = sp if sp >= 40 else max_chars
        piece = rest[:cut].strip()
        if piece:
            chunks.append(piece)
        rest = rest[cut:].strip()
    return chunks
