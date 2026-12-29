"""Non-leaking API-key & provider error classification with fallback guidance.

Prevents invalid API keys (e.g. Gemini Live 1008 policy violation) from leaving
the native desktop app stuck without clear remediation. Never logs or echoes keys
and never requires Ollama or an offline conversational LLM.
"""
from __future__ import annotations

import re
import threading
import time
from typing import Any

_KEY_REDACT_RE = re.compile(
    r"(?:AIza[0-9A-Za-z_-]{10,}|gh[pousr]_[0-9A-Za-z]{10,}|sk-[0-9A-Za-z_-]{10,}|Bearer\s+\S+)",
    re.IGNORECASE,
)

_FALLBACK_ORDER = ("omniroute", "groq", "openrouter", "nvidia", "huggingface")

_lock = threading.RLock()
_provider_state: dict[str, dict[str, Any]] = {}


def redact_error(message: str) -> str:
    clean = str(message or "").strip()
    return _KEY_REDACT_RE.sub("[REDACTED]", clean)[:240]


def classify_provider_error(provider: str, error: str | Exception) -> dict[str, Any]:
    """Classify a provider/WebSocket failure into an actionable, non-leaking state."""
    raw = redact_error(str(error))
    low = raw.lower()
    prov = str(provider or "unknown").strip().lower()

    if "api key not valid" in low or "invalid api key" in low or "1008" in low or "401" in low or "unauthorized" in low:
        kind = "INVALID_API_KEY"
        cooldown_s = 300.0
        retryable = False
        action = (
            "Update your authorized API key inside AYAT Hub -> Connections -> Connected Accounts, "
            "or select another configured authorized provider (no Ollama required)."
        )
    elif "429" in low or "quota" in low or "rate limit" in low or "resource_exhausted" in low:
        kind = "QUOTA_OR_RATE_LIMIT"
        cooldown_s = 120.0
        retryable = True
        action = "Quota or rate limit reached. Wait for cooldown or switch to another authorized provider."
    elif "403" in low or "permission" in low or "forbidden" in low:
        kind = "PERMISSION_DENIED"
        cooldown_s = 180.0
        retryable = False
        action = "Check API key scopes/billing settings in your provider console."
    elif "timeout" in low or "timed out" in low or "1006" in low or "connection" in low:
        kind = "TRANSIENT_NETWORK"
        cooldown_s = 15.0
        retryable = True
        action = "Temporary network interruption. Check internet access and retry."
    else:
        kind = "UNKNOWN_PROVIDER_ERROR"
        cooldown_s = 30.0
        retryable = True
        action = "Inspect diagnostic logs and verify the selected provider configuration."

    entry = {
        "provider": prov,
        "kind": kind,
        "retryable": retryable,
        "cooldown_s": cooldown_s,
        "cooldown_until": time.monotonic() + cooldown_s,
        "message": raw,
        "action": action,
        "suggested_fallbacks": [p for p in _FALLBACK_ORDER if p != prov],
        "ollama_required": False,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with _lock:
        _provider_state[prov] = entry
    return dict(entry)


def get_provider_health_snapshot() -> list[dict[str, Any]]:
    now = time.monotonic()
    with _lock:
        out = []
        for prov, st in sorted(_provider_state.items()):
            remaining = max(0.0, round(float(st["cooldown_until"]) - now, 1))
            out.append({
                "provider": prov,
                "kind": st["kind"],
                "retryable": st["retryable"],
                "cooldown_remaining_s": remaining,
                "message": st["message"],
                "action": st["action"],
                "updated_at": st["updated_at"],
            })
        return out


def clear_provider_health(provider: str | None = None) -> None:
    with _lock:
        if provider is None:
            _provider_state.clear()
        else:
            _provider_state.pop(str(provider).strip().lower(), None)
