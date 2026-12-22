"""
core/accounts_hub.py — Honest connected-account diagnostics, least-privilege status,
and token revocation for external services. Never exposes raw secrets.
"""
from __future__ import annotations

from typing import Any

from core.security_hub import audit_event, is_emergency_stopped
from memory.config_manager import update_config_values, load_api_keys

PROVIDERS = (
    {"id": "gemini", "label": "Google Gemini", "key": "gemini_api_key", "note": "Primary AI voice & reasoning"},
    {"id": "github", "label": "GitHub REST", "key": "github_token", "note": "Optional higher-rate repo research"},
    {"id": "tmdb", "label": "TMDB Movies", "key": "tmdb_api_key", "note": "Movie metadata & streaming lookup"},
    {"id": "telegram", "label": "Telegram Bot", "key": "telegram_bot_token", "note": "Official Bot API messaging"},
    {"id": "whatsapp_biz", "label": "WhatsApp Cloud API", "key": "whatsapp_token", "note": "Official Business Cloud API"},
    {"id": "gmail", "label": "Gmail", "key": "google_oauth_token", "note": "Requires OAuth 2.0 credentials"},
    {"id": "calendar", "label": "Google Calendar", "key": "google_oauth_token", "note": "Requires independent calendar read scope"},
    {"id": "outlook", "label": "Outlook / MS Graph", "key": "ms_graph_token", "note": "Requires Microsoft Graph OAuth"},
    {"id": "meta", "label": "Instagram / Facebook", "key": "meta_access_token", "note": "Requires Meta Graph permissions"},
)


def get_account_statuses() -> list[dict[str, Any]]:
    cfg = load_api_keys()
    out: list[dict[str, Any]] = []
    for p in PROVIDERS:
        val = str(cfg.get(p["key"]) or "").strip()
        configured = len(val) > 8
        business_id = str(cfg.get("whatsapp_business_account_id") or "").strip()
        status = "configured_unverified" if configured else "not_configured"
        if configured and p["id"] == "whatsapp_biz" and not (business_id.isascii() and business_id.isdigit() and len(business_id) <= 32):
            status = "missing_configuration"
        out.append({
            "id": p["id"],
            "label": p["label"],
            "key_name": p["key"],
            "status": status,
            "note": p["note"],
        })
    return out


def verify_account_connection(provider_id: str, timeout: float = 5.0) -> dict[str, Any]:
    """Verify a provider-specific read operation, never sending or posting."""
    import json
    import re
    import urllib.error
    import urllib.parse
    import urllib.request

    def result(status, **extra):
        return {"ok": status == "authenticated", "id": provider_id,
                "status": status, "send_verified": False, **extra}

    if is_emergency_stopped():
        return result("emergency_stopped")
    cfg = load_api_keys()
    entry = next((p for p in PROVIDERS if p["id"] == provider_id), None)
    if not entry:
        return result("unknown_provider")
    tok = str(cfg.get(entry["key"]) or "").strip()
    if len(tok) <= 8:
        return result("not_configured")
    bearer = {"Authorization": f"Bearer {tok}", "User-Agent": "AYAT/1.0"}
    graph = "https://graph.facebook.com/v27.0"
    waba = str(cfg.get("whatsapp_business_account_id") or "").strip()
    if provider_id == "whatsapp_biz" and not re.fullmatch(r"[0-9]{1,32}", waba):
        return result("missing_configuration", note="Save a WhatsApp Business account ID first.")
    tmdb_url = "https://api.themoviedb.org/3/movie/11"
    tmdb_headers = bearer
    if re.fullmatch(r"[a-fA-F0-9]{32}", tok):
        tmdb_url += "?" + urllib.parse.urlencode({"api_key": tok})
        tmdb_headers = {}
    probes = {
        "github": ("https://api.github.com/user", bearer, "account profile", lambda d: bool(d.get("login"))),
        "gemini": ("https://generativelanguage.googleapis.com/v1beta/models", {"x-goog-api-key": tok}, "model list", lambda d: isinstance(d.get("models"), list)),
        "telegram": (f"https://api.telegram.org/bot{urllib.parse.quote(tok, safe=':')}/getMe", {}, "bot identity", lambda d: d.get("ok") is True and isinstance(d.get("result"), dict) and bool(d["result"].get("id"))),
        "tmdb": (tmdb_url, tmdb_headers, "movie metadata", lambda d: d.get("id") == 11),
        "whatsapp_biz": (f"{graph}/{waba}?fields=id", bearer, "business account access", lambda d: str(d.get("id")) == waba),
        "gmail": ("https://gmail.googleapis.com/gmail/v1/users/me/profile", bearer, "mailbox profile", lambda d: isinstance(d.get("emailAddress"), str) and "@" in d["emailAddress"]),
        "calendar": ("https://www.googleapis.com/calendar/v3/users/me/calendarList?maxResults=1", bearer, "calendar list", lambda d: isinstance(d.get("items"), list)),
        "outlook": ("https://graph.microsoft.com/v1.0/me/mailFolders?$top=1&$select=id", bearer, "mail folders", lambda d: isinstance(d.get("value"), list)),
        "meta": (f"{graph}/me?fields=id", bearer, "Graph identity only", lambda d: bool(d.get("id"))),
    }
    url, headers, scope, validate = probes[provider_id]

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    try:
        req = urllib.request.Request(url, headers=headers, method="GET")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(req, timeout=timeout) as resp:
            code = resp.status
            raw = resp.read(65537)
            if len(raw) > 65536 or not 200 <= code < 300:
                return result("invalid_response", http_status=code, probe_scope=scope)
            data = json.loads(raw)
            valid = isinstance(data, dict) and not data.get("error") and validate(data)
            if valid:
                # A slow response cannot re-authenticate a locally revoked or
                # replaced credential; emergency stop takes precedence.
                current = load_api_keys()
                if is_emergency_stopped():
                    return result("emergency_stopped")
                if (str(current.get(entry["key"]) or "").strip() != tok or
                        (provider_id == "whatsapp_biz" and
                         str(current.get("whatsapp_business_account_id") or "").strip() != waba)):
                    return result("configuration_changed", note="Verify the current credential again.")
            return result("authenticated" if valid else "invalid_response",
                          http_status=code, probe_scope=scope)
    except urllib.error.HTTPError as exc:
        st = "auth_required" if exc.code in (401, 403) else f"http_{exc.code}"
        return result(st, http_status=exc.code, probe_scope=scope)
    except (ValueError, TypeError):
        return result("invalid_response", probe_scope=scope)
    except Exception as exc:
        return result("unreachable", error=type(exc).__name__, probe_scope=scope)


def set_whatsapp_business_account_id(value: str) -> dict[str, Any]:
    import re

    clean = value.strip()
    if clean and not re.fullmatch(r"[0-9]{1,32}", clean):
        return {"ok": False, "error": "A numeric WhatsApp Business account ID is required."}
    key = "whatsapp_business_account_id"
    update_config_values({key: clean} if clean else {}, remove=() if clean else (key,))
    return {"ok": True, "configured": bool(clean)}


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
