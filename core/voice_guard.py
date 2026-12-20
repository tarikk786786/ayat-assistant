"""
core/voice_guard.py — AYAT personality/tone presets, Hinglish/Urdu settings,
wake-word & owner voiceprint enrollment (consent-gated) without modifying
protected brain logic.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

import numpy as np

from core.security_hub import audit_event, is_permitted, set_permission

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
PERSONALITY_FILE = CONFIG_DIR / "ayat_personality.json"
VOICEPRINT_FILE = CONFIG_DIR / "owner_voiceprint.json"

_lock = threading.RLock()

PERSONALITY_MODES = ("affectionate", "cheerful", "playful", "caring", "serious")
LANGUAGE_STYLES = ("hinglish_indian", "english_indian", "roman_urdu", "auto")

DEFAULT_PERSONALITY: dict[str, Any] = {
    "mode": "affectionate",
    "language_style": "hinglish_indian",
    "response_length": "balanced",  # concise | balanced | detailed
    "reasoning_depth": "smart",     # fast | smart
    "islamic_greetings": True,
    "proactive_checkins": True,
    "daily_briefing_enabled": True,
    "wake_phrase": "Hey AYAT",
    "continuous_mode": True,
    "owner_verification_enabled": False,
}


def get_personality_config() -> dict[str, Any]:
    with _lock:
        cfg = dict(DEFAULT_PERSONALITY)
        try:
            if PERSONALITY_FILE.exists():
                raw = json.loads(PERSONALITY_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    cfg.update(raw)
        except Exception:
            pass
        return cfg


def update_personality_config(**kwargs: Any) -> dict[str, Any]:
    with _lock:
        cfg = get_personality_config()
        for k, v in kwargs.items():
            if k in DEFAULT_PERSONALITY:
                cfg[k] = v
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        PERSONALITY_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    audit_event("personality_update", kwargs)
    return cfg


def build_personality_context() -> str:
    """Short runtime directive injected alongside prompt.txt."""
    cfg = get_personality_config()
    return (
        f"[AYAT STYLE]\n"
        f"Current mood/tone: {cfg['mode']}. "
        f"Preferred language style: {cfg['language_style']} "
        f"(use natural female Indian grammar, e.g., 'main kar rahi hoon'). "
        f"Response length: {cfg.get('response_length', 'balanced')}. "
        f"Reasoning depth: {cfg.get('reasoning_depth', 'smart')}. "
        f"Islamic warmth: {'on' if cfg['islamic_greetings'] else 'subtle'}.\n"
    )


def detect_emotion(text: str) -> str:
    """Lightweight keyword-based emotion/sentiment cue detector."""
    low = str(text or "").lower()
    if any(w in low for w in ("sad", "tired", "stressed", "upset", "dukhi", "thak", "pareshan", "lonely")):
        return "tired_or_sad"
    if any(w in low for w in ("happy", "great", "awesome", "alhamdulillah", "mashaallah", "love", "khush")):
        return "happy_or_grateful"
    if any(w in low for w in ("angry", "annoyed", "frustrated", "gussa", "broken", "error")):
        return "frustrated"
    return "neutral"


def enroll_owner_voiceprint(pcm_samples: np.ndarray, sample_rate: int = 16000, consent: bool = False) -> dict[str, Any]:
    """Enroll owner spectral profile only with explicit consent."""
    if not consent:
        return {"ok": False, "error": "Explicit owner consent is required for voice enrollment."}
    arr = np.asarray(pcm_samples, dtype=np.float32).flatten()
    if arr.size < sample_rate:
        return {"ok": False, "error": "Need at least 1 second of clear speech to enroll."}
    spec = np.abs(np.fft.rfft(arr[:sample_rate]))
    bins = np.array_split(spec, 32)
    profile = [float(np.mean(b)) for b in bins]
    norm = float(np.linalg.norm(profile)) or 1.0
    vec = [round(x / norm, 6) for x in profile]
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    VOICEPRINT_FILE.write_text(json.dumps({"enrolled": True, "vector": vec}, indent=2), encoding="utf-8")
    audit_event("voiceprint_enrolled", {"dims": len(vec)})
    return {"ok": True, "dims": len(vec)}


def verify_owner_voiceprint(pcm_samples: np.ndarray, sample_rate: int = 16000) -> dict[str, Any]:
    if not VOICEPRINT_FILE.exists():
        return {"ok": False, "enrolled": False, "verified": False, "reason": "No owner voiceprint enrolled."}
    arr = np.asarray(pcm_samples, dtype=np.float32).flatten()
    if arr.size < sample_rate // 2:
        return {"ok": False, "enrolled": True, "verified": False, "reason": "Audio sample too short."}
    stored = json.loads(VOICEPRINT_FILE.read_text(encoding="utf-8")).get("vector", [])
    spec = np.abs(np.fft.rfft(arr[:min(len(arr), sample_rate)]))
    bins = np.array_split(spec, 32)
    prof = np.array([float(np.mean(b)) for b in bins], dtype=np.float32)
    prof = prof / (np.linalg.norm(prof) or 1.0)
    ref = np.array(stored, dtype=np.float32)
    sim = float(np.dot(prof, ref))
    return {"ok": True, "enrolled": True, "verified": sim >= 0.72, "similarity": round(sim, 3)}


def get_voice_status() -> dict[str, Any]:
    cfg = get_personality_config()
    return {
        "mic_enabled": is_permitted("mic_enabled"),
        "wake_phrase": cfg["wake_phrase"],
        "continuous_mode": cfg["continuous_mode"],
        "owner_enrolled": VOICEPRINT_FILE.exists(),
        "personality": cfg,
    }


def emergency_mute_mic() -> dict[str, Any]:
    set_permission("mic_enabled", False)
    audit_event("emergency_mic_mute", {})
    return {"ok": True, "mic_enabled": False}
