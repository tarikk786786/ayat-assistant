"""Actual SDK Streamable HTTP and SSE over loopback with disposable bearer auth.

No accounts or external hosts: the fixture provides an echo tool and a failing
tool. The registry, SDK, HTTP server, approval state and JSON-RPC are real.
"""
from __future__ import annotations

from contextlib import contextmanager
import importlib.util
import socket
import tempfile
import threading
import time
from pathlib import Path
import unittest
from unittest.mock import patch

SECRET = "fixture-mcp-token-not-real"


@contextmanager
def loopback_mcp(transport):
    from mcp.server.fastmcp import FastMCP
    import uvicorn

    calls = []
    requests = []
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    sdk = FastMCP("AYAT virtual fixture", host="127.0.0.1", port=port, log_level="ERROR")

    @sdk.tool()
    def echo(text: str) -> str:
        calls.append(text)
        return text

    @sdk.tool()
    def failure() -> str:
        raise ValueError("fixture tool failed")

    app = sdk.sse_app() if transport == "sse" else sdk.streamable_http_app()

    async def authenticated(scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            authorized = headers.get(b"authorization") == ("Bearer " + SECRET).encode()
            requests.append(authorized)
            if not authorized:
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body", "body": b"Fixture auth required"})
                return
        await app(scope, receive, send)

    server = uvicorn.Server(uvicorn.Config(authenticated, log_level="critical",
                                          access_log=False, lifespan="on",
                                          timeout_graceful_shutdown=2))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.02)
        if not server.started:
            raise RuntimeError("Loopback MCP fixture did not start")
        yield f"http://127.0.0.1:{port}/" + ("sse" if transport == "sse" else "mcp"), calls, requests
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()
        if thread.is_alive():
            raise RuntimeError("Loopback MCP fixture did not stop")


@unittest.skipUnless(importlib.util.find_spec("mcp") and importlib.util.find_spec("uvicorn"),
                     "Optional test MCP SDK or ASGI runner unavailable")
class RemoteMCPAcceptance(unittest.TestCase):
    def test_authenticated_real_sdk_transports(self):
        from core import mcp_registry as registry, security_hub
        from memory import config_manager

        for transport in ("streamable-http", "sse"):
            with self.subTest(transport=transport), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(registry, "REG_FILE", Path(tmp) / "mcp.json"), \
                    patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                    patch.object(registry, "audit_event"), \
                    patch.object(security_hub, "is_emergency_stopped", return_value=False) as stop, \
                    patch.object(security_hub, "tool_execution_blocked", return_value=False), \
                    loopback_mcp(transport) as (endpoint, calls, requests):
                self.assertTrue(registry.register_server("fixture", transport, endpoint, bearer_token="wrong-token")["ok"])
                self.assertFalse(registry.list_server_tools("fixture")["ok"])
                self.assertEqual(requests, [])
                self.assertTrue(registry.set_server_approved("fixture", True)["ok"])
                wrong = registry.list_server_tools("fixture", timeout=4)
                self.assertFalse(wrong["ok"], wrong)
                self.assertIn(False, requests, wrong)
                self.assertIn("401", wrong["error"])
                self.assertEqual(calls, [])

                registry.register_server("fixture", transport, endpoint, bearer_token=SECRET)
                self.assertFalse(registry.list_server_tools("fixture")["ok"])
                registry.set_server_approved("fixture", True)
                discovery = registry.list_server_tools("fixture")
                self.assertTrue(discovery["ok"], discovery)
                self.assertEqual({x["name"] for x in discovery["tools"]}, {"echo", "failure"})
                result = registry.call_server_tool("fixture", "echo", {"text": "Namaste, AYAT"})
                self.assertTrue(result["ok"], result)
                self.assertIn("Namaste, AYAT", result["wrapped"])
                self.assertIn("UNTRUSTED", result["wrapped"])
                self.assertEqual(calls, ["Namaste, AYAT"])
                bad = registry.call_server_tool("fixture", "failure", {})
                self.assertFalse(bad["ok"], bad)
                self.assertTrue(bad["result"]["isError"])
                self.assertNotIn(SECRET, str(bad))
                before = len(requests)
                stop.return_value = True
                self.assertFalse(registry.call_server_tool("fixture", "echo", {"text": "blocked"})["ok"])
                self.assertEqual(len(requests), before)
                stop.return_value = False
                registry.set_server_approved("fixture", False)
                self.assertFalse(registry.call_server_tool("fixture", "echo", {"text": "disabled"})["ok"])
                self.assertEqual(len(requests), before)
                self.assertTrue(registry.remove_server("fixture")["ok"])
                self.assertEqual(config_manager.load_api_keys(), {})
                self.assertEqual(calls, ["Namaste, AYAT"])


if __name__ == "__main__":
    unittest.main()
