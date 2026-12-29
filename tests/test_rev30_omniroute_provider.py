"""Tests for opt-in loopback OmniRoute router adapter in core/multi_brain.py."""
from __future__ import annotations

import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import multi_brain  # noqa: E402


class _MockRouterHandler(BaseHTTPRequestHandler):
    expected_key = "rk-test-key-12345"
    mode = "ok"

    def log_message(self, fmt, *args):
        return

    def _send(self, code: int, body: dict, ctype: str = "application/json"):
        raw = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.headers.get("Authorization") != f"Bearer {self.expected_key}":
            return self._send(401, {"error": "unauthorized"})
        if self.path == "/v1/models":
            return self._send(200, {"data": [
                {"id": "free/llama-3"},
                {"id": "bad id with spaces"},
                {"id": f"leak-{self.expected_key}"},
            ]})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        ln = int(self.headers.get("Content-Length") or "0")
        if ln > 0:
            _ = self.rfile.read(ln)
        if self.headers.get("Authorization") != f"Bearer {self.expected_key}":
            return self._send(401, {"error": "unauthorized"})
        if self.mode == "429":
            return self._send(429, {"error": "rate limited"})
        if self.mode == "echo_key":
            return self._send(200, {
                "model": "upstream-x",
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": f"oops {self.expected_key}"}}],
            })
        if self.mode == "tool_call":
            return self._send(200, {
                "model": "upstream-x",
                "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "hi", "tool_calls": [{}]}}],
            })
        return self._send(200, {
            "model": "upstream-model",
            "choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Wa alaikum assalam!"}}],
        })


class TestRev30OmniRouteProvider(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), _MockRouterHandler)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def test_discover_filters_invalid_and_key_echo(self):
        res = multi_brain.omniroute_discover(port=self.port, client_key="rk-test-key-12345")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["models"], ["free/llama-3"])
        self.assertFalse(res["model_identity_verified"])

    def test_chat_success_and_rejects_bad_auth_429_echo_tools(self):
        _MockRouterHandler.mode = "ok"
        res = multi_brain.omniroute_chat("salaam", "free/llama-3", port=self.port, client_key="rk-test-key-12345")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["text"], "Wa alaikum assalam!")
        self.assertEqual(res["reported_model"], "upstream-model")
        self.assertFalse(res["model_identity_verified"])

        bad = multi_brain.omniroute_chat("salaam", "free/llama-3", port=self.port, client_key="wrong-key")
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["status"], 401)

        _MockRouterHandler.mode = "429"
        rl = multi_brain.omniroute_chat("salaam", "free/llama-3", port=self.port, client_key="rk-test-key-12345")
        self.assertFalse(rl["ok"])
        self.assertEqual(rl["status"], 429)

        _MockRouterHandler.mode = "echo_key"
        ek = multi_brain.omniroute_chat("salaam", "free/llama-3", port=self.port, client_key="rk-test-key-12345")
        self.assertFalse(ek["ok"])
        self.assertIn("discarded", ek["error"])

        _MockRouterHandler.mode = "tool_call"
        tc = multi_brain.omniroute_chat("salaam", "free/llama-3", port=self.port, client_key="rk-test-key-12345")
        self.assertFalse(tc["ok"])

    def test_omniroute_not_selected_automatically_in_default_chains(self):
        for chain in multi_brain.TASK_ROUTING.values():
            self.assertNotIn("omniroute", chain)
        self.assertFalse(multi_brain.PROVIDERS["omniroute"]["free_or_local"])


if __name__ == "__main__":
    unittest.main()
