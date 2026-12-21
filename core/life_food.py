"""Food-service setup through the existing MCP registry, never auto-order."""
from __future__ import annotations

SWIGGY_SERVERS = {
    "swiggy-food": "https://mcp.swiggy.com/food",
    "swiggy-instamart": "https://mcp.swiggy.com/im",
    "swiggy-dineout": "https://mcp.swiggy.com/dineout",
}
BUILDER_URL = "https://mcp.swiggy.com/builders/"
FOOD_URL = "https://www.swiggy.com/"


def setup_status() -> dict:
    from core.mcp_registry import list_servers
    existing = {server.get("name"): server for server in list_servers()}
    results = {}
    for name, url in SWIGGY_SERVERS.items():
        srv = existing.get(name)
        results[name] = ("not registered" if srv is None else
                         "endpoint differs; review manually" if srv.get("endpoint") != url else
                         "registered; authentication and capability checks required" if srv.get("approved") and srv.get("enabled") else
                         "registered; awaiting approval and provider authentication")
    return {"providers": results, "builder_url": BUILDER_URL, "ordering": "Manual website checkout only"}


def stage_servers() -> dict:
    """Only called from an explicit Hub click. Do not replace existing entries."""
    from core.security_hub import is_emergency_stopped
    from core.mcp_registry import register_missing_servers
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop active"}
    created = register_missing_servers(SWIGGY_SERVERS, "Official Swiggy MCP; setup only, OAuth/access required")
    return {"ok": True, "added_unapproved": created, **setup_status()}
