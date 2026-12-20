"""
core/mcp_registry.py — Approved MCP server registry, schema validation,
health checks, and permission management for AYAT.
Never auto-installs or runs unapproved servers.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from core.security_hub import audit_event

BASE_DIR = Path(__file__).resolve().parent.parent
REG_FILE = BASE_DIR / "config" / "mcp_registry.json"
_lock = threading.RLock()


def sdk_available() -> bool:
    return importlib.util.find_spec("mcp") is not None


def _load() -> dict[str, Any]:
    with _lock:
        if not REG_FILE.exists():
            return {"servers": []}
        try:
            data = json.loads(REG_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {"servers": []}
        except Exception:
            return {"servers": []}


def _save(data: dict[str, Any]) -> None:
    with _lock:
        REG_FILE.parent.mkdir(parents=True, exist_ok=True)
        REG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def list_servers() -> list[dict[str, Any]]:
    return list(_load().get("servers") or [])


def register_server(
    name: str,
    transport: str,
    endpoint: str,
    description: str = "",
    approved: bool = False,
) -> dict[str, Any]:
    name = name.strip()
    if not name or not endpoint.strip():
        return {"ok": False, "error": "Server name and endpoint/command are required."}
    if transport not in ("stdio", "sse", "streamable-http"):
        return {"ok": False, "error": f"Unsupported MCP transport: {transport}"}

    with _lock:
        data = _load()
        servers = [s for s in (data.get("servers") or []) if s.get("name") != name]
        entry = {
            "name": name,
            "transport": transport,
            "endpoint": endpoint.strip(),
            "description": description.strip(),
            "approved": bool(approved),
            "enabled": bool(approved),
            "added_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        servers.append(entry)
        data["servers"] = servers
        _save(data)

    audit_event("mcp_register", {"name": name, "transport": transport, "approved": bool(approved)})
    return {"ok": True, "server": entry}


def set_server_enabled(name: str, enabled: bool) -> dict[str, Any]:
    with _lock:
        data = _load()
        for s in data.get("servers") or []:
            if s.get("name") == name:
                if enabled and not s.get("approved"):
                    return {"ok": False, "error": f"Server '{name}' is not approved yet."}
                s["enabled"] = bool(enabled)
                _save(data)
                audit_event("mcp_toggle", {"name": name, "enabled": bool(enabled)})
                return {"ok": True, "server": s}
    return {"ok": False, "error": f"MCP server '{name}' not found."}


def remove_server(name: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        before = len(data.get("servers") or [])
        data["servers"] = [s for s in (data.get("servers") or []) if s.get("name") != name]
        if len(data["servers"]) == before:
            return {"ok": False, "error": f"Server '{name}' not found."}
        _save(data)
    audit_event("mcp_remove", {"name": name})
    return {"ok": True}


def health_check_server(name: str) -> dict[str, Any]:
    for s in list_servers():
        if s.get("name") == name:
            if not s.get("enabled"):
                return {"ok": False, "status": "disabled", "sdk_installed": sdk_available()}
            if s.get("transport") == "stdio":
                cmd = s.get("endpoint", "").split()[0]
                found = shutil.which(cmd) is not None
                return {
                    "ok": found and sdk_available(),
                    "status": "ready" if (found and sdk_available()) else "missing_binary_or_sdk",
                    "binary_found": found,
                    "sdk_installed": sdk_available(),
                }
            return {"ok": sdk_available(), "status": "configured" if sdk_available() else "mcp_sdk_missing"}
    return {"ok": False, "status": "not_found"}
