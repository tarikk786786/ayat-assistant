"""Allowlisted settings for existing AYAT infrastructure adapters."""
from __future__ import annotations

from urllib.parse import urlsplit

from core.security_hub import audit_event, tool_execution_blocked
from memory.config_manager import load_api_keys, update_config_values

# (config key, label, endpoint type); all values may be sensitive.
SERVICES = {
    "activepieces": ("Activepieces / connectors", (
        ("activepieces_url", "Server URL (optional)", "http"),
        ("activepieces_mcp_url", "MCP endpoint URL", "http"),
        ("activepieces_token", "Bearer token (optional)", ""),
    ), "Connect apps in Activepieces, then paste the MCP endpoint here. Save only a trusted server."),
    "rsshub": ("RSSHub / news", (("rsshub_url", "RSSHub server URL", "http"),),
               "Use your own RSSHub instance. A route test is needed to verify sources."),
    "livekit": ("LiveKit / mobile calls", (
        ("livekit_url", "LiveKit WebSocket URL", "ws"),
        ("livekit_api_key", "API key", ""),
        ("livekit_api_secret", "API secret", ""),
    ), "Configure your LiveKit instance. Credentials alone do not prove media or phone connectivity."),
    "vercel": ("Vercel / projects", (("vercel_token", "Access token", ""),),
               "Use a scoped personal access token for project listing."),
}

# Matches the actual MultiBrain provider IDs, not an independent AI router.
MODEL_SERVICES = {
    "groq": "Groq", "openrouter": "OpenRouter", "nvidia": "NVIDIA NIM",
    "huggingface": "Hugging Face", "deepseek": "DeepSeek",
    "aimlapi": "AI/ML API", "sarvam": "Sarvam AI",
}
for _provider, _label in MODEL_SERVICES.items():
    SERVICES["model_" + _provider] = (
        _label, (("provider_" + _provider + "_api_key", "API key", ""),),
        "Save a provider key for the existing AI routing controller. Provider quotas and pricing apply; no paid-only route is automatically enabled.",
    )


def valid_endpoint(value: str, kind: str) -> bool:
    try:
        u = urlsplit(value)
        secure, local = ("https", "http") if kind == "http" else ("wss", "ws")
        return bool(u.hostname and not u.username and not u.password and not u.fragment
                    and (u.scheme == secure or (u.scheme == local and u.hostname in ("localhost", "127.0.0.1", "::1")))
                    and not any(c.isspace() for c in value))
    except ValueError:
        return False


def service_fields(service: str) -> dict:
    if service not in SERVICES:
        return {}
    cfg = load_api_keys()
    return {key: bool(str(cfg.get(key) or "").strip()) for key, _, _ in SERVICES[service][1]}


def save_service(service: str, values: dict[str, str]) -> dict:
    if service not in SERVICES:
        return {"ok": False, "error": "Unknown service."}
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active."}
    fields = {key: kind for key, _, kind in SERVICES[service][1]}
    if set(values) - set(fields):
        return {"ok": False, "error": "Unknown configuration field."}
    updates = {}
    for key, value in values.items():
        value = value.strip()
        if not value:
            continue  # blank keeps an existing entry; disconnect explicitly clears
        if fields[key] and not valid_endpoint(value, fields[key]):
            return {"ok": False, "error": "Use a secure endpoint or a local loopback address."}
        updates[key] = value
    if not updates:
        return {"ok": False, "error": "Enter at least one value."}
    update_config_values(updates)
    if service == "activepieces":
        from core.mcp_registry import remove_server
        # Force a fresh discovery after an explicit owner configuration change.
        remove_server("activepieces")
    audit_event("service_configured", {"service": service})
    return {"ok": True, "status": "configured_unverified", "fields_present": service_fields(service)}


def disconnect_service(service: str) -> dict:
    if service not in SERVICES:
        return {"ok": False, "error": "Unknown service."}
    update_config_values({}, remove=tuple(key for key, _, _ in SERVICES[service][1]))
    if service == "activepieces":
        from core.mcp_registry import remove_server
        remove_server("activepieces")
    audit_event("service_disconnected", {"service": service})
    return {"ok": True, "status": "local_settings_removed",
            "note": "Provider grants, environment credentials and already-running sessions are separate."}


def check_service(service: str) -> dict:
    if tool_execution_blocked():
        return {"ok": False, "status": "emergency_stopped"}
    try:
        if service == "activepieces":
            from core.activepieces_gateway import get_gateway_status
            r = get_gateway_status()
            return {"ok": bool(r.get("ok")), "status": r.get("state"), "note": "MCP discovery only; check app permissions separately."}
        if service == "livekit":
            from core.livekit_calling import get_livekit_status
            r = get_livekit_status()
            return {"ok": False, "status": "configured_unverified" if r.get("configured") else "not_configured",
                    "paired_devices": r.get("paired_devices"), "note": "Test an actual call in Calling & Mobile Access."}
        if service == "rsshub":
            return {"ok": False, "status": "configured_unverified" if any(service_fields(service).values()) else "not_configured",
                    "note": "Use Nearby Info to sync configured news routes."}
        if service.startswith("model_") and service[6:] in MODEL_SERVICES:
            from core.multi_brain import discover_provider_models
            provider = service[6:]
            if provider == "sarvam":
                return {"ok": False, "status": "configured_unverified" if any(service_fields(service).values()) else "not_configured",
                        "note": "Test actual STT/TTS through Voice & Communication."}
            r = discover_provider_models(provider)
            models = r.get("models")
            verified = bool(r.get("ok") and isinstance(models, list) and models)
            return {"ok": verified, "status": "model_list_verified" if verified else "not_verified",
                    "model_count": len(models) if isinstance(models, list) else 0}
        if service == "vercel":
            from core.dev_integrations import vercel_list_projects
            r = vercel_list_projects()
            return {"ok": bool(r.get("ok")), "status": "authenticated" if r.get("ok") else "not_verified"}
    except Exception:
        return {"ok": False, "status": "not_verified"}
    return {"ok": False, "status": "unknown_service"}
