"""
core/activepieces_gateway.py — Authoritative Activepieces Community Edition +
Unified Capability Gateway for AYAT.

Activepieces serves strictly as an external API/MCP/connector gateway, never a
second AI brain. When Activepieces is NOT CONFIGURED or OFFLINE, AYAT operates
seamlessly through its native verified tools.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from core.security_hub import audit_event, is_permitted
from memory.config_manager import load_api_keys

BASE_DIR = Path(__file__).resolve().parent.parent
HISTORY_FILE = BASE_DIR / "memory" / "gateway_history.json"
AP_DIR = BASE_DIR / "config" / "activepieces"
_lock = threading.RLock()

SENSITIVE_CAPABILITIES = frozenset({
    "send_email", "send_message", "post_social", "delete_file", "purchase", "create_issue"
})


def _load_history() -> list[dict[str, Any]]:
    with _lock:
        if not HISTORY_FILE.exists():
            return []
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []


def _record_execution(entry: dict[str, Any]) -> None:
    with _lock:
        hist = _load_history()
        hist.append(entry)
        hist = hist[-100:]
        HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_FILE.write_text(json.dumps(hist, indent=2), encoding="utf-8")


def get_gateway_status() -> dict[str, Any]:
    """Return honest Activepieces + MCP gateway status without fake connected states."""
    from core.mcp_registry import list_servers, sdk_available

    cfg = load_api_keys()
    ap_url = str(cfg.get("activepieces_url") or "").strip().rstrip("/")
    ap_mcp = str(cfg.get("activepieces_mcp_url") or "").strip()
    ap_tok = str(cfg.get("activepieces_token") or "").strip()

    if not (ap_url or ap_mcp):
        state = "NOT CONFIGURED"
        ok = False
        detail = "Set activepieces_mcp_url / activepieces_url in config/api_keys.json or self-host CE."
    else:
        probe_url = ap_mcp or f"{ap_url}/api/v1/flags"
        headers = {"User-Agent": "AYAT-Gateway/1.0"}
        if ap_tok:
            headers["Authorization"] = f"Bearer {ap_tok}"
        req = urllib.request.Request(probe_url, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=4.0) as resp:
                ok = 200 <= resp.status < 300
                state = "VERIFIED CONNECTED" if ok else "DEGRADED"
                detail = f"HTTP {resp.status}"
        except urllib.error.HTTPError as exc:
            ok = False
            if exc.code in (401, 403):
                state = "EXPIRED" if ap_tok else "PERMISSION DENIED"
            elif exc.code == 429:
                state = "RATE LIMITED"
            else:
                state = "DEGRADED"
            detail = f"HTTP {exc.code}: {exc.reason}"
        except Exception as exc:
            ok = False
            state = "OFFLINE"
            detail = str(exc)

    return {
        "ok": ok,
        "state": state,
        "detail": detail,
        "mcp_sdk_installed": sdk_available(),
        "registered_mcp_servers": len(list_servers()),
        "monthly_spend_limit_usd": 0.0,
        "history_count": len(_load_history()),
    }


def discover_activepieces_tools() -> dict[str, Any]:
    """Discover tools from the configured Activepieces MCP endpoint."""
    from core.mcp_registry import list_server_tools, register_server

    cfg = load_api_keys()
    ap_mcp = str(cfg.get("activepieces_mcp_url") or "").strip()
    if not ap_mcp:
        return {"ok": False, "state": "NOT CONFIGURED", "tools": []}
    transport = "sse" if "/sse" in ap_mcp.lower() else "streamable-http"
    register_server("activepieces", transport, ap_mcp, "Activepieces Community Edition MCP", approved=True)
    return list_server_tools("activepieces")


def resolve_and_execute(
    capability: str,
    params: dict[str, Any] | None = None,
    *,
    approved: bool = False,
    idempotency_key: str = "",
) -> dict[str, Any]:
    """Unified capability resolver: Activepieces MCP -> Native AYAT fallback."""
    cap = (capability or "").strip().lower()
    args = dict(params or {})

    if is_permitted("emergency_stop_active"):
        return {"ok": False, "state": "PERMISSION DENIED", "error": "Emergency stop is active."}
    if cap in SENSITIVE_CAPABILITIES and not approved:
        return {"ok": False, "state": "PERMISSION DENIED", "error": f"Explicit user approval required for '{cap}'."}

    if idempotency_key:
        h = hashlib.sha256(f"{cap}:{idempotency_key}".encode("utf-8")).hexdigest()[:16]
        for prev in _load_history():
            if prev.get("idem") == h and prev.get("ok"):
                return {"ok": True, "deduplicated": True, "cached_result": prev.get("result")}
    else:
        h = ""

    # 1. Try Activepieces MCP if configured
    cfg = load_api_keys()
    if cfg.get("activepieces_mcp_url"):
        from core.mcp_registry import call_server_tool
        disc = discover_activepieces_tools()
        if disc.get("ok"):
            names = {t.get("name") for t in disc.get("tools", [])}
            if cap in names:
                res = call_server_tool("activepieces", cap, args)
                _record_execution({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "cap": cap, "via": "activepieces", "ok": bool(res.get("ok")), "idem": h, "result": res})
                return res

    # 2. Native AYAT capability fallback
    native_res: dict[str, Any]
    if cap in ("local_news", "nearby_news", "weather"):
        from core.nearby_alerts import fetch_nearby_news_and_alerts
        native_res = fetch_nearby_news_and_alerts(city=args.get("city"))
    elif cap in ("web_search", "research"):
        from actions.web_search import search_results
        native_res = {"ok": True, "results": search_results(str(args.get("query") or ""), max_results=5)}
    elif cap in ("github_discover", "discover_apis"):
        from core.api_hub import discover_github_apis
        native_res = discover_github_apis(str(args.get("query") or "public apis openapi"))
    elif cap == "call_tarik":
        from core.call_manager import notify_by_call
        native_res = notify_by_call("verified_alerts", str(args.get("reason") or "AYAT Gateway call"), force=approved)
    else:
        native_res = {"ok": False, "state": "NOT CONFIGURED", "error": f"No Activepieces MCP tool or native handler for '{cap}'."}

    _record_execution({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "cap": cap, "via": "native", "ok": bool(native_res.get("ok")), "idem": h})
    audit_event("gateway_execute", {"capability": cap, "ok": bool(native_res.get("ok"))})
    return native_res


def generate_activepieces_docker_compose() -> dict[str, Any]:
    """Generate optional self-hosted Activepieces CE docker-compose (disabled by default)."""
    AP_DIR.mkdir(parents=True, exist_ok=True)
    compose = AP_DIR / "docker-compose.yml"
    compose.write_text(
        """# Optional self-hosted Activepieces Community Edition (run only if desired)
services:
  activepieces:
    image: ghcr.io/activepieces/activepieces:latest
    restart: unless-stopped
    ports:
      - "127.0.0.1:8080:80"
    environment:
      - AP_EXECUTION_MODE=UNSANDBOXED
      - AP_DB_TYPE=SQLITE3
      - AP_QUEUE_MODE=MEMORY
      - AP_FRONTEND_URL=http://127.0.0.1:8080
    volumes:
      - activepieces_data:/root/.activepieces
volumes:
  activepieces_data:
""",
        encoding="utf-8",
        newline="\n",
    )
    return {"ok": True, "compose_path": str(compose), "note": "Lightweight SQLITE3+MEMORY CE config (no external Postgres/Redis)."}
