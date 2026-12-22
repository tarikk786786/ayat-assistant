"""
core/accounts_hub.py — Honest connected-account diagnostics, least-privilege status,
and token revocation for external services. Never exposes raw secrets.
"""
from __future__ import annotations

from typing import Any

from core.security_hub import audit_event
from memory.config_manager import update_config_values, load_api_keys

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
        configured = len(val) > 8
        out.append({
            "id": p["id"],
            "label": p["label"],
            "key_name": p["key"],
            "status": "configured_unverified" if configured else "not_configured",
            "note": p["note"],
        })
    return out


def verify_account_connection(provider_id: str, timeout: float = 5.0) -> dict[str, Any]:
    """Perform a live lightweight authentication check for the given provider."""
    import urllib.error
    import urllib.request

    cfg = load_api_keys()
    entry = next((p for p in PROVIDERS if p["id"] == provider_id), None)
    if not entry:
        return {"ok": False, "status": "unknown_provider"}
    tok = str(cfg.get(entry["key"]) or "").strip()
    if len(tok) <= 8:
        return {"ok": False, "id": provider_id, "status": "not_configured"}

    probes = {
        "github": ("https://api.github.com/user", {"Authorization": f"Bearer {tok}", "User-Agent": "AYAT/1.0"}),
        "gemini": (f"https://generativelanguage.googleapis.com/v1beta/models?key={tok}", {}),
        "telegram": (f"https://api.telegram.org/bot{tok}/getMe", {}),
    }
    if provider_id not in probes:
        return {"ok": False, "id": provider_id, "status": "configured_unverified", "note": "Live probe requires OAuth endpoint"}

    url, headers = probes[provider_id]
    req = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as resp:
            return {"ok": 200 <= resp.status < 300, "id": provider_id, "status": "authenticated", "http_status": resp.status}
    except urllib.error.HTTPError as exc:
        st = "auth_required" if exc.code in (401, 403) else f"http_{exc.code}"
        return {"ok": False, "id": provider_id, "status": st, "http_status": exc.code}
    except Exception as exc:
        return {"ok": False, "id": provider_id, "status": "unreachable", "error": type(exc).__name__}


def set_account_token(key_name: str, token_value: str) -> dict[str, Any]:
    valid_keys = {p["key"] for p in PROVIDERS}
    if key_name not in valid_keys:
        return {"ok": False, "error": f"Unknown provider key: {key_name}"}
    clean = token_value.strip()
    update_config_values({key_name: clean} if clean else {}, remove=() if clean else (key_name,))
    audit_event("account_token_update", {"key_name": key_name, "configured": bool(clean)})
    return {"ok": True, "configured": bool(clean)}


def revoke_account_token(key_name: str) -> dict[str, Any]:
    """Remove local credentials, not revoke the provider-side OAuth grant."""
    result = set_account_token(key_name, "")
    if result.get("ok"):
        result["note"] = "Removed locally; revoke provider access in the provider account if needed."
    return result
