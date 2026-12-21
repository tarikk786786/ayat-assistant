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
                    "ok": found,
                    "status": "ready" if found else "missing_binary",
                    "binary_found": found,
                    "sdk_installed": sdk_available(),
                }
            return {"ok": True, "status": "configured", "transport": s.get("transport")}
    return {"ok": False, "status": "not_found"}


def _stdio_rpc_session(endpoint: str, calls: list[dict[str, Any]], timeout: float = 10.0) -> dict[str, Any]:
    """Run an initialized JSON-RPC 2.0 MCP STDIO session (initialize -> initialized -> requests)."""
    import shlex
    import subprocess

    argv = [a.strip('"') for a in shlex.split(endpoint, posix=False)]
    if not argv or shutil.which(argv[0]) is None:
        return {"ok": False, "error": f"Executable not found: {argv[0] if argv else ''}"}

    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        assert proc.stdin and proc.stdout
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "AYAT", "version": "1.0"},
            }},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
        ] + calls
        payload = "\n".join(json.dumps(m) for m in msgs) + "\n"
        out, err = proc.communicate(input=payload, timeout=timeout)
        responses = []
        for line in out.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                responses.append(json.loads(line))
            except Exception:
                pass
        return {"ok": bool(responses), "responses": responses, "stderr": err.strip()[:300]}
    except subprocess.TimeoutExpired:
        proc.kill()
        return {"ok": False, "error": f"MCP STDIO timed out after {timeout}s"}
    finally:
        if proc.poll() is None:
            proc.kill()


def _remote_mcp_session(
    transport: str,
    endpoint: str,
    tool_name: str | None = None,
    arguments: dict[str, Any] | None = None,
    timeout: float = 12.0,
) -> dict[str, Any]:
    """Connect to a remote Streamable HTTP or SSE MCP server via official mcp SDK."""
    if not sdk_available():
        return {"ok": False, "error": "Official 'mcp' Python SDK is not installed."}
    import asyncio

    async def _run() -> dict[str, Any]:
        from mcp import ClientSession
        if transport == "sse":
            from mcp.client.sse import sse_client
            ctx_mgr = sse_client(endpoint)
        else:
            from mcp.client.streamable_http import streamablehttp_client
            ctx_mgr = streamablehttp_client(endpoint)
        async with ctx_mgr as streams:
            read_s, write_s = streams[0], streams[1]
            async with ClientSession(read_s, write_s) as sess:
                await sess.initialize()
                if tool_name is None:
                    res = await sess.list_tools()
                    tools = [{"name": t.name, "description": t.description or ""} for t in (res.tools or [])]
                    return {"ok": True, "tools": tools}
                res = await sess.call_tool(tool_name, arguments or {})
                content = [getattr(c, "text", str(c)) for c in (res.content or [])]
                return {"ok": True, "result": {"content": content, "isError": bool(getattr(res, "isError", False))}}

    try:
        return asyncio.run(asyncio.wait_for(_run(), timeout=timeout))
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def list_server_tools(name: str, timeout: float = 10.0) -> dict[str, Any]:
    """Initialize an approved STDIO, SSE, or Streamable-HTTP MCP server and list tools."""
    srv = next((s for s in list_servers() if s.get("name") == name), None)
    if not srv:
        return {"ok": False, "error": f"Server '{name}' not found"}
    if not srv.get("enabled") or not srv.get("approved"):
        return {"ok": False, "error": f"Server '{name}' is disabled or unapproved"}
    tr = srv.get("transport", "stdio")
    if tr in ("sse", "streamable-http"):
        res = _remote_mcp_session(tr, srv["endpoint"], tool_name=None, timeout=timeout)
        if res.get("ok"):
            res["server"] = name
        return res
    if tr != "stdio":
        return {"ok": False, "error": f"Unsupported transport: {tr}"}

    res = _stdio_rpc_session(srv["endpoint"], [{"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}], timeout=timeout)
    if not res.get("ok"):
        return res
    for r in res.get("responses", []):
        if r.get("id") == 2 and "result" in r:
            tools = r["result"].get("tools") or []
            return {"ok": True, "server": name, "tools": tools}
    return {"ok": False, "error": "No tools/list response from MCP server", "raw": res}


def call_server_tool(name: str, tool_name: str, arguments: dict[str, Any] | None = None, timeout: float = 15.0) -> dict[str, Any]:
    """Invoke a real tool on an approved STDIO, SSE, or Streamable-HTTP MCP server."""
    from core.security_hub import wrap_untrusted

    srv = next((s for s in list_servers() if s.get("name") == name), None)
    if not srv or not srv.get("enabled") or not srv.get("approved"):
        return {"ok": False, "error": f"MCP server '{name}' unavailable or unapproved"}
    tr = srv.get("transport", "stdio")
    if tr in ("sse", "streamable-http"):
        res = _remote_mcp_session(tr, srv["endpoint"], tool_name=tool_name, arguments=arguments, timeout=timeout)
        if res.get("ok"):
            audit_event("mcp_tool_call", {"server": name, "tool": tool_name})
            return {"ok": True, "server": name, "tool": tool_name, "wrapped": wrap_untrusted(f"mcp:{name}:{tool_name}", json.dumps(res["result"])), "result": res["result"]}
        return res
    if tr != "stdio":
        return {"ok": False, "error": f"Unsupported MCP transport: {tr}"}

    req = {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": tool_name, "arguments": arguments or {}}}
    res = _stdio_rpc_session(srv["endpoint"], [req], timeout=timeout)
    if not res.get("ok"):
        return res
    for r in res.get("responses", []):
        if r.get("id") == 3:
            if "error" in r:
                return {"ok": False, "error": r["error"]}
            result = r.get("result") or {}
            audit_event("mcp_tool_call", {"server": name, "tool": tool_name})
            return {"ok": True, "server": name, "tool": tool_name, "wrapped": wrap_untrusted(f"mcp:{name}:{tool_name}", json.dumps(result)), "result": result}
    return {"ok": False, "error": "No tools/call response from MCP server"}
