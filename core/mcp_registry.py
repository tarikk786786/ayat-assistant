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

from core.paths import data_dir

BASE_DIR = data_dir()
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
        from core.settings_service import _atomic_write_json
        _atomic_write_json(REG_FILE, data)


def list_servers() -> list[dict[str, Any]]:
    return list(_load().get("servers") or [])


def _credential_key(name: str) -> str:
    import hashlib
    return "mcp_token_" + hashlib.sha256(name.encode()).hexdigest()


def set_server_approved(name: str, approved: bool) -> dict[str, Any]:
    """Explicit owner trust decision; approval does not execute the server."""
    from core.security_hub import tool_execution_blocked
    if approved and tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active."}
    with _lock:
        data = _load()
        for server in data.get("servers", []):
            if server.get("name") == name:
                server["approved"] = bool(approved)
                server["enabled"] = bool(approved)
                _save(data)
                audit_event("mcp_approval", {"name": name, "approved": bool(approved)})
                return {"ok": True, "name": name, "approved": bool(approved)}
    return {"ok": False, "error": "Server not found."}


def register_server(
    name: str,
    transport: str,
    endpoint: str,
    description: str = "",
    approved: bool = False,
    *, bearer_token: str | None = None,
) -> dict[str, Any]:
    name = name.strip()
    if not name or not endpoint.strip():
        return {"ok": False, "error": "Server name and endpoint/command are required."}
    if transport not in ("stdio", "sse", "streamable-http"):
        return {"ok": False, "error": f"Unsupported MCP transport: {transport}"}

    if bearer_token and transport == "stdio":
        return {"ok": False, "error": "Bearer credentials are only for remote MCP."}
    if transport != "stdio":
        from core.connection_settings import valid_endpoint
        if not valid_endpoint(endpoint.strip(), "http"):
            return {"ok": False, "error": "Use HTTPS or a loopback MCP URL."}
    with _lock:
        data = _load()
        previous = next((s for s in data.get("servers", []) if s.get("name") == name), None)
        from memory.config_manager import update_config_values
        key = _credential_key(name)
        changed = previous is None or previous.get("endpoint") != endpoint.strip() or previous.get("transport") != transport
        if bearer_token is not None or (previous is not None and changed):
            token = str(bearer_token or "").strip()
            update_config_values({key: token} if token else {}, remove=() if token else (key,))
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


def register_missing_servers(endpoints: dict[str, str], description: str) -> list[str]:
    """Stage reviewed endpoints without replacing an existing credential or approval."""
    from core.security_hub import is_emergency_stopped
    if is_emergency_stopped():
        raise PermissionError("Emergency stop active")
    with _lock:
        existing = {server.get("name") for server in list_servers()}
        added = []
        for name, endpoint in endpoints.items():
            if name not in existing:
                res = register_server(name, "streamable-http", endpoint, description, approved=False)
                if res.get("ok"):
                    added.append(name)
        return added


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
        from memory.config_manager import load_api_keys, update_config_values
        if _credential_key(name) in load_api_keys():
            update_config_values({}, remove=(_credential_key(name),))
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
    import queue
    import shlex
    import subprocess

    try:
        argv = [arg.strip('"') for arg in shlex.split(endpoint, posix=False)]
        if not argv or shutil.which(argv[0]) is None:
            return {"ok": False, "error": "MCP executable not found"}
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    except (ValueError, OSError) as exc:
        return {"ok": False, "error": f"MCP process launch failed ({type(exc).__name__})"}
    deadline = time.monotonic() + max(0.1, float(timeout))
    messages: queue.Queue = queue.Queue(maxsize=128)
    stop = threading.Event()
    stderr_count = [0]
    responses: list[dict] = []

    def publish(item):
        while not stop.is_set():
            try:
                messages.put(item, timeout=0.05)
                return
            except queue.Full:
                continue

    def read_stdout():
        try:
            for line in iter(lambda: proc.stdout.readline(1024 * 1024 + 1), ""):
                if stop.is_set():
                    break
                if len(line) > 1024 * 1024:
                    publish(RuntimeError("MCP response exceeds size limit"))
                    return
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        publish(obj)
                except ValueError:
                    continue
        except (OSError, ValueError):
            pass
        finally:
            publish(None)

    def drain_stderr():
        try:
            for line in iter(lambda: proc.stderr.read(4096), ""):
                stderr_count[0] += len(line)
        except (OSError, ValueError):
            pass

    def send(message):
        # Bound request size and writing time even if the child never reads stdin.
        payload = json.dumps(message) + "\n"
        if len(payload.encode("utf-8")) > 1024 * 1024:
            raise ValueError("MCP request exceeds size limit")
        done = threading.Event()
        errors = []
        def write():
            try:
                proc.stdin.write(payload)
                proc.stdin.flush()
            except (OSError, ValueError) as exc:
                errors.append(exc)
            finally:
                done.set()
        threading.Thread(target=write, daemon=True).start()
        if not done.wait(max(0, deadline - time.monotonic())):
            raise TimeoutError("MCP write timed out")
        if errors:
            raise RuntimeError("MCP stdin closed")

    def receive(request_id):
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("MCP response timed out")
            try:
                obj = messages.get(timeout=remaining)
            except queue.Empty:
                raise TimeoutError("MCP response timed out") from None
            if obj is None:
                raise RuntimeError("MCP server closed stdout")
            if isinstance(obj, Exception):
                raise obj
            if obj.get("id") == request_id:
                responses.append(obj)
                return obj

    threads = [threading.Thread(target=read_stdout, daemon=True),
               threading.Thread(target=drain_stderr, daemon=True)]
    for thread in threads:
        thread.start()
    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                         "clientInfo": {"name": "AYAT", "version": "1.0"}}})
        init = receive(1)
        if "result" not in init:
            return {"ok": False, "error": "MCP initialize rejected", "responses": responses}
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        for request in calls:
            from core.security_hub import tool_execution_blocked
            if tool_execution_blocked():
                return {"ok": False, "error": "Emergency stop active"}
            send(request)
            if "id" in request:
                receive(request["id"])
        return {"ok": True, "responses": responses}
    except (TimeoutError, RuntimeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        stop.set()
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass
        for thread in threads:
            thread.join(timeout=0.1)
        for stream in (proc.stdin, *(stream for stream, thread in zip((proc.stdout, proc.stderr), threads) if not thread.is_alive())):
            try:
                stream.close()
            except (OSError, ValueError):
                pass
        if stderr_count[0]:
            # Never include raw server stderr (may contain authorization headers).
            audit_event("mcp_stderr", {"characters": stderr_count[0]})


def _remote_headers_for_server(srv: dict[str, Any] | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    if not srv:
        return headers
    if isinstance(srv.get("headers"), dict):
        for k, v in srv["headers"].items():
            if k and v is not None:
                headers[str(k)] = str(v)
    if "Authorization" not in headers:
        from memory.config_manager import load_api_keys
        token = str(load_api_keys().get(_credential_key(str(srv.get("name") or ""))) or "").strip()
        if token:
            headers["Authorization"] = f"Bearer {token}"
    if srv.get("name") == "activepieces" and "Authorization" not in headers:
        try:
            from memory.config_manager import load_api_keys
            tok = str(load_api_keys().get("activepieces_token") or "").strip()
            if tok:
                headers["Authorization"] = f"Bearer {tok}"
        except Exception:
            pass
    return headers


def _remote_mcp_session(
    transport: str,
    endpoint: str,
    tool_name: str | None = None,
    arguments: dict[str, Any] | None = None,
    timeout: float = 12.0,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Connect to a remote Streamable HTTP or SSE MCP server via official mcp SDK."""
    if not sdk_available():
        return {"ok": False, "error": "Official 'mcp' Python SDK is not installed."}
    import asyncio
    from urllib.parse import urlsplit

    # Local servers must not be routed through a corporate/SOCKS proxy. Keep
    # environment proxy and TLS behavior for all non-loopback endpoints.
    parsed_endpoint = urlsplit(endpoint)
    local = parsed_endpoint.scheme == "http" and parsed_endpoint.hostname in ("127.0.0.1", "localhost", "::1")
    options = {}
    if local:
        import httpx
        def direct_loopback_client(headers=None, timeout=None, auth=None):
            return httpx.AsyncClient(headers=headers, timeout=timeout or httpx.Timeout(30, read=300),
                                     auth=auth, trust_env=False, follow_redirects=False)
        options["httpx_client_factory"] = direct_loopback_client

    async def _run() -> dict[str, Any]:
        from mcp import ClientSession
        hdrs = dict(headers or {})
        if transport == "sse":
            from mcp.client.sse import sse_client
            ctx_mgr = sse_client(endpoint, headers=hdrs or None, **options)
        else:
            from mcp.client.streamable_http import streamablehttp_client
            ctx_mgr = streamablehttp_client(endpoint, headers=hdrs or None, **options)
        async with ctx_mgr as streams:
            read_s, write_s = streams[0], streams[1]
            async with ClientSession(read_s, write_s) as sess:
                await sess.initialize()
                if tool_name is None:
                    res = await sess.list_tools()
                    tools = [
                        {
                            "name": t.name,
                            "description": t.description or "",
                            "inputSchema": getattr(t, "inputSchema", None) or {},
                        }
                        for t in (res.tools or [])
                    ]
                    return {"ok": True, "tools": tools}
                res = await sess.call_tool(tool_name, arguments or {})
                content = [getattr(c, "text", str(c)) for c in (res.content or [])]
                is_err = bool(getattr(res, "isError", False))
                return {
                    "ok": not is_err,
                    "error": "; ".join(str(x) for x in content) if is_err else "",
                    "result": {"content": content, "isError": is_err},
                }

    try:
        return asyncio.run(asyncio.wait_for(_run(), timeout=timeout))
    except Exception as exc:
        # SDK task groups wrap HTTP failures. Preserve status without echoing
        # URLs, bearer headers, or private exception messages.
        import httpx
        pending = [exc]
        while pending:
            err = pending.pop()
            if isinstance(err, httpx.HTTPStatusError):
                return {"ok": False, "error": f"MCP HTTP {err.response.status_code}"}
            pending.extend(getattr(err, "exceptions", ()))
        return {"ok": False, "error": f"MCP connection failed ({type(exc).__name__})"}


def list_server_tools(name: str, timeout: float = 10.0) -> dict[str, Any]:
    """Initialize an approved STDIO, SSE, or Streamable-HTTP MCP server and list tools."""
    from core.security_hub import tool_execution_blocked
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active"}
    srv = next((s for s in list_servers() if s.get("name") == name), None)
    if not srv:
        return {"ok": False, "error": f"Server '{name}' not found"}
    if not srv.get("enabled") or not srv.get("approved"):
        return {"ok": False, "error": f"Server '{name}' is disabled or unapproved"}
    tr = srv.get("transport", "stdio")
    if tr in ("sse", "streamable-http"):
        res = _remote_mcp_session(
            tr,
            srv["endpoint"],
            tool_name=None,
            timeout=timeout,
            headers=_remote_headers_for_server(srv),
        )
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
    from core.security_hub import is_emergency_stopped, wrap_untrusted

    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active; MCP tool call blocked."}

    srv = next((s for s in list_servers() if s.get("name") == name), None)
    if not srv or not srv.get("enabled") or not srv.get("approved"):
        return {"ok": False, "error": f"MCP server '{name}' unavailable or unapproved"}
    # Commerce is setup/discovery-only until an operation-specific approval flow exists.
    # A blanket server approval does not authorize a purchase.
    from urllib.parse import urlparse
    if urlparse(str(srv.get("endpoint", ""))).hostname == "mcp.swiggy.com":
        return {"ok": False, "error": "Swiggy tool execution is disabled in AYAT pending transactional approval support. Use manual checkout."}
    tr = srv.get("transport", "stdio")
    if tr in ("sse", "streamable-http"):
        res = _remote_mcp_session(
            tr,
            srv["endpoint"],
            tool_name=tool_name,
            arguments=arguments,
            timeout=timeout,
            headers=_remote_headers_for_server(srv),
        )
        result = res.get("result") or {}
        if res.get("ok") and not result.get("isError"):
            audit_event("mcp_tool_call", {"server": name, "tool": tool_name})
            return {"ok": True, "server": name, "tool": tool_name, "wrapped": wrap_untrusted(f"mcp:{name}:{tool_name}", json.dumps(result)), "result": result}
        err_msg = res.get("error") or "; ".join(str(x) for x in (result.get("content") or [])) or "MCP tool returned isError=true"
        audit_event("mcp_tool_error", {"server": name, "tool": tool_name, "status": "remote_tool_failed"})
        return {"ok": False, "server": name, "tool": tool_name, "error": err_msg, "result": result}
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
            if result.get("isError"):
                content = result.get("content") or []
                err_msg = "; ".join(str(c.get("text", c) if isinstance(c, dict) else c) for c in content) or "MCP tool returned isError=true"
                audit_event("mcp_tool_error", {"server": name, "tool": tool_name, "status": "stdio_tool_failed"})
                return {"ok": False, "server": name, "tool": tool_name, "error": err_msg, "result": result}
            audit_event("mcp_tool_call", {"server": name, "tool": tool_name})
            return {"ok": True, "server": name, "tool": tool_name, "wrapped": wrap_untrusted(f"mcp:{name}:{tool_name}", json.dumps(result)), "result": result}
    return {"ok": False, "error": "No tools/call response from MCP server"}
