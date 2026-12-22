"""
core/settings_service.py — Authoritative, validated, atomic settings service for AYAT.

Eliminates conflicting configuration copies and silently discarded keys.
All writes are thread-safe and atomic (temp file + os.replace).
"""
from __future__ import annotations

import json
import math
import re
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

from core.paths import data_dir

BASE_DIR = data_dir()
CONFIG_DIR = BASE_DIR / "config"
SETTINGS_FILE = CONFIG_DIR / "ayat_personality.json"

_lock = threading.RLock()
_listeners: list[Callable[[dict[str, Any]], None]] = []

LANGUAGE_STYLE_LABELS: dict[str, str] = {
    "hinglish_indian": "Hinglish (Hindi + Urdu + English)",
    "roman_urdu": "Urdu & Hindi (Roman Hindustani)",
    "hindi": "Hindi",
    "urdu": "Urdu",
    "hindustani": "Hindi & Urdu (Hindustani)",
    "english_indian": "English (Indian)",
    "auto": "Auto (Hindi & Urdu first)",
}

PERSONALITY_MODE_LABELS: dict[str, str] = {
    "affectionate": "Affectionate & Caring",
    "cheerful": "Cheerful & Warm",
    "playful": "Playful & Sweet",
    "caring": "Gentle & Supportive",
    "serious": "Focused & Calm",
}

SETTINGS_SCHEMA: dict[str, dict[str, Any]] = {
    "mode": {"type": str, "default": "affectionate", "choices": tuple(PERSONALITY_MODE_LABELS)},
    "language_style": {"type": str, "default": "hinglish_indian", "choices": tuple(LANGUAGE_STYLE_LABELS)},
    "response_length": {"type": str, "default": "balanced", "choices": ("concise", "balanced", "detailed")},
    "reasoning_depth": {"type": str, "default": "smart", "choices": ("fast", "smart")},
    "islamic_greetings": {"type": bool, "default": True},
    "proactive_checkins": {"type": bool, "default": True},
    "daily_briefing_enabled": {"type": bool, "default": True},
    "wake_phrase": {"type": str, "default": "Hey AYAT"},
    "continuous_mode": {"type": bool, "default": True},
    "owner_verification_enabled": {"type": bool, "default": False},
    "kokoro_voice": {"type": str, "default": "hf_alpha", "choices": ("hf_alpha", "hf_beta", "hi-IN-SwaraNeural", "ur-IN-GulNeural", "en-IN-NeerjaNeural")},
    "tts_speed": {"type": float, "default": 0.98, "min": 0.5, "max": 2.0},
    "resource_mode": {"type": str, "default": "auto", "choices": ("auto", "ultra_low_power", "lightweight", "balanced", "performance")},
    "camera_enabled": {"type": bool, "default": False},
    "calling_audio_only": {"type": bool, "default": True},
    "life_intelligence_enabled": {"type": bool, "default": True},
    "life_meal_checkins": {"type": bool, "default": True},
    "life_rest_checkins": {"type": bool, "default": True},
    "life_context_checkins": {"type": bool, "default": True},
    "life_breakfast_time": {"type": str, "default": "08:00", "format": "hhmm"},
    "life_lunch_time": {"type": str, "default": "13:00", "format": "hhmm"},
    "life_dinner_time": {"type": str, "default": "20:00", "format": "hhmm"},
    "life_bedtime": {"type": str, "default": "23:00", "format": "hhmm"},
    "life_quiet_start": {"type": str, "default": "23:30", "format": "hhmm"},
    "life_quiet_end": {"type": str, "default": "07:00", "format": "hhmm"},
    "life_cooldown_minutes": {"type": float, "default": 30.0, "min": 15, "max": 120},

}


def default_settings() -> dict[str, Any]:
    return {k: spec["default"] for k, spec in SETTINGS_SCHEMA.items()}


def on_settings_change(cb: Callable[[dict[str, Any]], None]) -> None:
    with _lock:
        if cb not in _listeners:
            _listeners.append(cb)


def _atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except Exception:
            pass
        raise


def _parse_bool_strict(key: str, value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        low = value.strip().lower()
        if low in ("true", "1", "yes", "on"):
            return True
        if low in ("false", "0", "no", "off"):
            return False
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise ValueError(f"Invalid boolean value {value!r} for '{key}'")


def _validate_value(key: str, value: Any) -> Any:
    if key not in SETTINGS_SCHEMA:
        raise ValueError(f"Unknown setting key: '{key}'")
    spec = SETTINGS_SCHEMA[key]
    expected = spec["type"]
    if expected is bool:
        val = _parse_bool_strict(key, value)
    elif expected is float:
        if isinstance(value, bool):
            raise ValueError(f"'{key}' must be a finite number")
        try:
            val = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"'{key}' must be a finite number") from exc
        if not math.isfinite(val):
            raise ValueError(f"'{key}' must be a finite number")
        if "min" in spec and val < spec["min"]:
            val = float(spec["min"])
        if "max" in spec and val > spec["max"]:
            val = float(spec["max"])
        val = round(val, 2)
    else:
        if not isinstance(value, str):
            raise ValueError(f"'{key}' must be text")
        val = value.strip()
    if spec.get("format") == "hhmm" and not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", val):
        raise ValueError(f"'{key}' must use 24-hour HH:MM time")
    if "choices" in spec and val not in spec["choices"]:
        raise ValueError(f"Invalid value '{val}' for '{key}'; allowed: {spec['choices']}")
    return val


def load_settings(path: Path | None = None) -> dict[str, Any]:
    target = path or SETTINGS_FILE
    with _lock:
        cfg = default_settings()
        if target.exists():
            try:
                raw = json.loads(target.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for k, v in raw.items():
                        if k in SETTINGS_SCHEMA:
                            try:
                                cfg[k] = _validate_value(k, v)
                            except ValueError:
                                pass
            except Exception:
                pass
        return cfg


def update_settings(updates: dict[str, Any], *, path: Path | None = None, strict: bool = False) -> dict[str, Any]:
    """Validate and atomically persist settings; never silently drop registered keys."""
    target = path or SETTINGS_FILE
    errors: list[str] = []
    with _lock:
        cfg = load_settings(target)
        for k, v in updates.items():
            try:
                cfg[k] = _validate_value(k, v)
            except ValueError as exc:
                errors.append(str(exc))
        if strict and errors:
            raise ValueError("; ".join(errors))
        _atomic_write_json(target, cfg)
        snapshot = dict(cfg)
        listeners = list(_listeners)
    for cb in listeners:
        try:
            cb(snapshot)
        except Exception:
            pass
    if errors:
        snapshot["_validation_warnings"] = errors
    return snapshot
