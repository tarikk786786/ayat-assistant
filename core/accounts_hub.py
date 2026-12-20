"""
core/accounts_hub.py — Honest connected-account diagnostics, least-privilege status,
and token revocation for external services. Never exposes raw secrets.
"""
from __future__ import annotations

from typing import Any

from core.security_hub import audit_event
from memory.config_manager import _read_for_write, _write_config, load_api_keys

PROVIDERS = (
    {"id": "gemini", "label": "Google Gemini", "key": "gemini_api_key", "note": "Primary AI voice & reasoning"},
    {"id": "github", "label": "GitHub REST", "key": "github_token", "note": "Optional higher-rate repo research"},
    {"id": "tmdb", "label": "TMDB Movies", "key": "tmdb_api_key", "note": "Movie metadata & streaming lookup"},
    {"id": "telegram", "label": "Telegram Bot", "key": "telegram_bot_token", "note": "Official Bot API messaging"},
    {"id": "whatsapp_biz", "label": "WhatsApp Cloud API", "key": "whatsapp_token", "note": "Official Business Cloud API"},
    {"id": "gmail", "label": "Gmail / Google Calendar", "key": "google_oauth_token", "note": "Requires OAuth 2.0 credentials"},
    {"id": "outlook", "label": "Outlook / MS Graph", "key": "ms_graph_token", "note": "Requires Microsoft Graph OAuth"},
    {"id": "meta", "label": "Instagram / Facebook", "key": "meta_access_token", "note": "Requires Meta Graph permissions"},
)


def get_account_statuses() -> list[dict[str, Any]]:
    cfg = load_api_keys()
    out: list[dict[str, Any]] = []
    for p in PROVIDERS:
        val = str(cfg.get(p["key"]) or "").strip()
        connected = len(val) > 8
        out.append({
            "id": p["id"],
            "label": p["label"],
            "key_name": p["key"],
            "status": "connected" if connected else "not_configured",
            "note": p["note"],
        })
    return out


def set_account_token(key_name: str, token_value: str) -> dict[str, Any]:
    valid_keys = {p["key"] for p in PROVIDERS}
    if key_name not in valid_keys:
        return {"ok": False, "error": f"Unknown provider key: {key_name}"}
    data = _read_for_write()
    clean = token_value.strip()
    if clean:
        data[key_name] = clean
    else:
        data.pop(key_name, None)
    _write_config(data)
    audit_event("account_token_update", {"key_name": key_name, "configured": bool(clean)})
    return {"ok": True, "configured": bool(clean)}


def revoke_account_token(key_name: str) -> dict[str, Any]:
    return set_account_token(key_name, "")
