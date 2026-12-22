"""Offline human-style integration journeys; no real accounts or sends.

Actual subprocess JSON-RPC, approval worker and SQLite/config persistence.
Provider HTTP replies are synthetic contract fixtures, not live authentication.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError


SECRET = "fixture-token-not-real-123"
REPLIES = {
    "github": {"login": "fixture"},
    "gemini": {"models": []},
    "telegram": {"ok": True, "result": {"id": 123}},
    "tmdb": {"id": 11},
    "whatsapp_biz": {"id": "12345"},
    "gmail": {"emailAddress": "fixture@example.invalid"},
    "calendar": {"items": []},
    "outlook": {"value": []},
    "meta": {"id": "123"},
}


def response(data):
    mock = Mock()
    mock.status = 200
    mock.read.return_value = json.dumps(data).encode()
    ctx = Mock()
    ctx.__enter__ = Mock(return_value=mock)
    ctx.__exit__ = Mock(return_value=False)
    return ctx


class AccountJourney(unittest.TestCase):
    def test_setup_verify_revoke_each_provider(self):
        from core import accounts_hub as accounts
        from memory import config_manager
        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(accounts, "audit_event"), patch.object(accounts, "is_emergency_stopped", return_value=False), \
                patch("urllib.request.build_opener") as factory:
            opener = factory.return_value
            self.assertFalse(accounts.set_whatsapp_business_account_id("bad/id")["ok"])
            self.assertTrue(accounts.set_whatsapp_business_account_id("12345")["ok"])
            for provider in accounts.PROVIDERS:
                pid, key = provider["id"], provider["key"]
                with self.subTest(provider=pid):
                    self.assertEqual(accounts.verify_account_connection(pid)["status"], "not_configured")
                    self.assertTrue(accounts.set_account_token(key, SECRET)["ok"])
                    self.assertNotIn(SECRET, str(accounts.get_account_statuses()))
                    opener.open.return_value = response(REPLIES[pid])
                    result = accounts.verify_account_connection(pid)
                    self.assertEqual(result["status"], "authenticated", result)
                    self.assertFalse(result["send_verified"])
                    self.assertNotIn(SECRET, str(result))
                    req = opener.open.call_args.args[0]
                    self.assertEqual(req.get_method(), "GET")
                    self.assertTrue(req.full_url.startswith("https://"))
                    opener.open.return_value = response({"unexpected": True})
                    self.assertEqual(accounts.verify_account_connection(pid)["status"], "invalid_response")
                    self.assertTrue(accounts.revoke_account_token(key)["ok"])
                    self.assertEqual(accounts.verify_account_connection(pid)["status"], "not_configured")

    def test_expired_rate_limited_timeout_no_waba_emergency(self):
        from core import accounts_hub as accounts
        cfg = {"google_oauth_token": SECRET, "whatsapp_token": SECRET}
        with patch.object(accounts, "load_api_keys", return_value=cfg), \
                patch.object(accounts, "is_emergency_stopped", return_value=False) as stop, \
                patch("urllib.request.build_opener") as factory:
            self.assertEqual(accounts.verify_account_connection("whatsapp_biz")["status"], "missing_configuration")
            factory.assert_not_called()
            for code, expected in ((401, "auth_required"), (403, "auth_required"), (429, "http_429"), (302, "http_302")):
                with self.subTest(code=code):
                    factory.return_value.open.side_effect = HTTPError("https://example.invalid", code, SECRET, {}, None)
                    res = accounts.verify_account_connection("gmail")
                    self.assertEqual(res["status"], expected)
                    self.assertNotIn(SECRET, str(res))
            factory.return_value.open.side_effect = TimeoutError(SECRET)
            self.assertEqual(accounts.verify_account_connection("gmail")["status"], "unreachable")
            stop.return_value = True
            factory.reset_mock()
            self.assertEqual(accounts.verify_account_connection("gmail")["status"], "emergency_stopped")
            factory.assert_not_called()


FIXTURE = '''
import json, pathlib, sys
log = pathlib.Path(sys.argv[1])
names = ["gmail_send_email", "whatsapp_send_message", "read_inbox", "failure"]
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    method = msg["method"]
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "fixture", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in names]}
    elif method == "tools/call":
        p = msg["params"]
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(p) + "\\n")
        result = {"isError": p["name"] == "failure", "content": [{"type": "text", "text": "SIMULATED ONLY"}]}
    else:
        result = {}
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result}), flush=True)
'''


class ConnectorJourney(unittest.TestCase):
    def test_discover_ask_cancel_approve_deduplicate_and_fail_closed(self):
        from core import activepieces_gateway as gateway, confirm, mcp_registry as mcp, security_hub
        from plugins import ayat_suite
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            server, log = root / "fixture.py", root / "calls.jsonl"
            server.write_text(FIXTURE, encoding="utf-8")
            command = f'"{sys.executable}" "{server}" "{log}"'
            with patch.object(mcp, "REG_FILE", root / "mcp.json"), patch.object(mcp, "audit_event"), \
                    patch.object(gateway, "HISTORY_FILE", root / "history.json"), patch.object(gateway, "audit_event"), \
                    patch.object(security_hub, "is_emergency_stopped", return_value=False), \
                    patch.object(gateway, "is_emergency_stopped", return_value=False) as stop, \
                    patch.object(gateway, "load_api_keys", return_value={"activepieces_mcp_url": "https://fixture.invalid/mcp"}), \
                    patch.object(confirm, "_pending", None), patch.object(confirm, "_show_cb", Mock()), \
                    patch.object(confirm, "_hide_cb", Mock()), patch.object(confirm, "_log_cb", Mock()):
                mcp.register_server("fixture", "stdio", command, approved=False)
                self.assertFalse(mcp.list_server_tools("fixture")["ok"])
                mcp.register_server("fixture", "stdio", command, approved=True)
                disc = mcp.list_server_tools("fixture")
                self.assertTrue(disc["ok"], disc)
                self.assertEqual(len(disc["tools"]), 4)
                self.assertFalse(log.exists())
                # Actual exposed assistant tool -> real pending approval -> worker -> local MCP.
                query = 'fixture|read_inbox|{"limit":1}'
                self.assertIn("CONFIRMATION_PENDING", ayat_suite.run({"action": "mcp_call", "query": query}))
                confirm.resolve(False)
                self.assertFalse(log.exists())
                completed = threading.Event()
                with patch.object(confirm, "_log_cb", side_effect=lambda msg: completed.set() if "Confirmed" in msg else None):
                    self.assertIn("CONFIRMATION_PENDING", ayat_suite.run({"action": "mcp_call", "query": query}))
                    confirm.resolve(True)
                    self.assertTrue(completed.wait(8))
                self.assertEqual(len(log.read_text().splitlines()), 1)
                real_call = mcp.call_server_tool
                with patch.object(gateway, "discover_activepieces_tools", return_value=disc), \
                        patch.object(mcp, "call_server_tool", side_effect=lambda _, cap, args: real_call("fixture", cap, args)):
                    for cap in ("gmail_send_email", "whatsapp_send_message"):
                        args = {"to": "fixture@example.invalid", "text": "virtual only"}
                        self.assertFalse(gateway.resolve_and_execute(cap, args)["ok"])
                        res = gateway.resolve_and_execute(cap, args, approved=True, idempotency_key=cap)
                        self.assertTrue(res["ok"], res)
                        self.assertIn("UNTRUSTED", res["wrapped"])
                        self.assertTrue(gateway.resolve_and_execute(cap, args, approved=True, idempotency_key=cap)["deduplicated"])
                        self.assertEqual(gateway.resolve_and_execute(cap, {"to": "other"}, approved=True, idempotency_key=cap)["state"], "IDEMPOTENCY CONFLICT")
                    self.assertEqual(len(log.read_text().splitlines()), 3)
                    self.assertFalse(gateway.resolve_and_execute("failure", approved=True)["ok"])
                    stop.return_value = True
                    self.assertFalse(gateway.resolve_and_execute("read_inbox", approved=True)["ok"])
                    self.assertEqual(len(log.read_text().splitlines()), 4)

    def test_no_blind_message_sends(self):
        from actions import send_message
        with patch.dict(sys.modules, {"plugins._whatsapp_core": None}), \
                patch.object(send_message, "_open_app", side_effect=AssertionError("blind desktop input")), \
                patch.object(send_message, "_open_browser_url", side_effect=AssertionError("blind browser input")):
            for platform in ("whatsapp", "telegram", "signal", "discord", "instagram", "messenger"):
                with self.subTest(platform=platform):
                    result = send_message._resolve_platform(platform)("fixture", "virtual")
                    self.assertIn("nothing was sent", result)


class APIJourney(unittest.TestCase):
    def test_discover_approve_free_fallback_cache_and_stop(self):
        from core import api_hub as api, security_hub
        with tempfile.TemporaryDirectory() as tmp, patch.object(api, "DB_PATH", Path(tmp) / "registry.db"), \
                patch.object(api, "_resp_cache", {}), patch.object(api, "_rate_buckets", {}), \
                patch.object(api, "audit_event"), patch.object(security_hub, "tool_execution_blocked", return_value=False) as stop, \
                patch("urllib.request.urlopen") as http:
            spec = {"info": {"title": "Virtual Weather"}, "servers": [{"url": "https://weather.example.invalid"}], "paths": {"/forecast": {}}}
            self.assertEqual(api.parse_openapi_spec(spec)["endpoints_count"], 1)
            with api._conn() as db:
                for i, price in enumerate(("free", "free", "paid")):
                    api._upsert_api(db, {"name": f"Fixture weather {i}", "base_url": f"https://fixture{i}.invalid", "category": "virtualweather", "pricing": price})
                db.commit()
            self.assertFalse(api.invoke_api_with_fallback("virtualweather")["ok"])
            http.assert_not_called()
            for entry in api.search_apis("virtualweather"):
                api.approve_api(entry["id"])
            self.assertEqual(len(api.select_best_api("virtualweather")), 2)
            http.side_effect = [TimeoutError("offline"), response({"temp": 25})]
            result = api.invoke_api_with_fallback("virtualweather", "/forecast")
            self.assertTrue(result["ok"], result)
            self.assertIn("UNTRUSTED", result["wrapped"])
            self.assertEqual(http.call_count, 2)
            self.assertTrue(api.invoke_api_with_fallback("virtualweather", "/forecast")["cached"])
            self.assertEqual(http.call_count, 2)
            stop.return_value = True
            self.assertFalse(api.invoke_api_with_fallback("virtualweather", "/forecast")["ok"])


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "Qt not installed")
class AccountUIJourney(unittest.TestCase):
    def test_select_save_verify_and_render_without_token(self):
        from PyQt6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton, QTextEdit
        from core import accounts_hub
        from memory import config_manager
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication.instance() or QApplication([])
        from gui.ayat_hub import AyatControlCenter
        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(accounts_hub, "audit_event"), patch.object(accounts_hub, "is_emergency_stopped", return_value=False), \
                patch("urllib.request.build_opener") as opener:
            hub = AyatControlCenter()
            hub._ensure_tab_built(10)
            page = hub._stack.widget(10)
            combo = page.findChild(QComboBox)
            combo.setCurrentIndex(combo.findText("Gmail"))
            token = next(x for x in page.findChildren(QLineEdit) if x.echoMode() == QLineEdit.EchoMode.Password)
            buttons = {x.text(): x for x in page.findChildren(QPushButton)}
            token.setText(SECRET)
            buttons["SAVE TOKEN"].click()
            self.assertEqual(token.text(), "")
            opener.return_value.open.return_value = response(REPLIES["gmail"])
            buttons["VERIFY LIVE AUTH"].click()
            deadline = time.monotonic() + 5
            while hub._jobs and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(.01)
            self.assertFalse(hub._jobs)
            output = page.findChild(QTextEdit).toPlainText()
            self.assertIn("authenticated", output)
            self.assertNotIn(SECRET, output)
            hub.deleteLater()


if __name__ == "__main__":
    unittest.main()
