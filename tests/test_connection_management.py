"""Disposable OAuth loopback, infrastructure config, and MCP owner controls."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError

SECRET = "fixture-secret-not-real"


class OAuthJourney(unittest.TestCase):
    def test_real_loopback_pkce_and_invalid_state(self):
        from core import account_oauth as oauth, accounts_hub
        from memory import config_manager
        for provider in ("gmail", "outlook"):
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                    patch.object(oauth, "tool_execution_blocked", return_value=False), \
                    patch.object(accounts_hub, "audit_event"), \
                    patch.object(oauth, "_exchange", return_value={"access_token": SECRET, "token_type": "Bearer"}) as exchange:
                observed = {}
                workers = []
                def browser(url):
                    parsed = urlsplit(url)
                    args = parse_qs(parsed.query)
                    observed.update(args)
                    self.assertIn(parsed.hostname, ("accounts.google.com", "login.microsoftonline.com"))
                    self.assertEqual(args["code_challenge_method"], ["S256"])
                    callback = args["redirect_uri"][0].replace("localhost", "127.0.0.1")
                    def request():
                        op = build_opener(ProxyHandler({}))
                        try:
                            op.open(callback + "?" + urlencode({"state": "wrong", "code": "stolen"}), timeout=3)
                        except HTTPError as exc:
                            observed["invalid_state_status"] = exc.code
                        with op.open(callback + "?" + urlencode({"state": args["state"][0], "code": "good-code"}), timeout=3) as response:
                            observed["valid_state_status"] = response.status
                    worker = threading.Thread(target=request)
                    workers.append(worker)
                    worker.start()
                    return True
                with patch.object(oauth.webbrowser, "open", side_effect=browser):
                    r = oauth.sign_in(provider, "fixture-client", "fixture-client-secret", timeout=5)
                for worker in workers:
                    worker.join(3)
                self.assertTrue(r["ok"], r)
                self.assertEqual(observed["invalid_state_status"], 400)
                self.assertEqual(observed["valid_state_status"], 200)
                self.assertNotIn(SECRET, str(r))
                self.assertFalse(r["send_verified"])
                url, data = exchange.call_args.args
                import base64
                import hashlib
                self.assertEqual(base64.urlsafe_b64encode(hashlib.sha256(data["code_verifier"].encode()).digest()).decode().rstrip("="), observed["code_challenge"][0])
                self.assertEqual(data["code"], "good-code")
                key = "google_oauth_token" if provider == "gmail" else "ms_graph_token"
                self.assertEqual(config_manager.load_api_keys()[key], SECRET)

    def test_cancel_denial_and_browser_failure_never_store(self):
        from core import account_oauth as oauth
        cancel = threading.Event()
        cancel.set()
        with patch.object(oauth, "tool_execution_blocked", return_value=False), \
                patch.object(oauth, "set_account_token") as save, patch.object(oauth.webbrowser, "open", return_value=False) as browser:
            self.assertEqual(oauth.sign_in("gmail", "id", "secret", cancel=cancel)["status"], "cancelled_or_emergency_stopped")
            browser.assert_not_called()
            self.assertEqual(oauth.sign_in("gmail", "id", "secret")["status"], "browser_unavailable")
            self.assertFalse(oauth.sign_in("gmail", "id")["ok"])
            save.assert_not_called()


class ManagementJourney(unittest.TestCase):
    def test_service_settings_persist_and_feed_real_backend(self):
        from core import connection_settings as settings, multi_brain
        from memory import config_manager
        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(settings, "audit_event"), patch.object(settings, "tool_execution_blocked", return_value=False):
            config_manager.update_config_values({"unrelated": "keep"})
            self.assertFalse(settings.save_service("rsshub", {"rsshub_url": "http://evil.example"})["ok"])
            self.assertFalse(settings.save_service("rsshub", {"rsshub_url": "https://user:password@host.invalid"})["ok"])
            self.assertFalse(settings.save_service("rsshub", {"other": SECRET})["ok"])
            self.assertTrue(settings.save_service("rsshub", {"rsshub_url": "http://127.0.0.1:1200"})["ok"])
            self.assertEqual(settings.check_service("rsshub")["status"], "configured_unverified")
            self.assertTrue(settings.save_service("model_groq", {"provider_groq_api_key": SECRET})["ok"])
            self.assertEqual(multi_brain._get_keys("groq")[0], SECRET)
            self.assertNotIn(SECRET, str(settings.service_fields("model_groq")))
            self.assertTrue(settings.disconnect_service("model_groq")["ok"])
            self.assertNotIn("provider_groq_api_key", config_manager.load_api_keys())
            self.assertEqual(config_manager.load_api_keys()["unrelated"], "keep")

    def test_mcp_owner_stages_approves_disables_rotates_and_disconnects(self):
        from core import mcp_registry as mcp, activepieces_gateway as gateway, security_hub
        from memory import config_manager
        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(mcp, "REG_FILE", Path(tmp) / "mcp.json"), patch.object(mcp, "audit_event"), \
                patch.object(security_hub, "tool_execution_blocked", return_value=False), \
                patch.object(gateway, "is_emergency_stopped", return_value=False):
            r = mcp.register_server("fixture", "streamable-http", "https://fixture.invalid/mcp", bearer_token=SECRET)
            self.assertTrue(r["ok"])
            self.assertNotIn(SECRET, str(mcp.list_servers()))
            self.assertFalse(mcp.list_servers()[0]["enabled"])
            self.assertEqual(mcp._remote_headers_for_server(mcp.list_servers()[0])["Authorization"], f"Bearer {SECRET}")
            self.assertTrue(mcp.set_server_approved("fixture", True)["ok"])
            self.assertTrue(mcp.list_servers()[0]["enabled"])
            self.assertTrue(mcp.set_server_approved("fixture", False)["ok"])
            self.assertFalse(mcp.list_server_tools("fixture")["ok"])
            mcp.register_server("fixture", "streamable-http", "https://other.invalid/mcp")
            self.assertNotIn("Authorization", mcp._remote_headers_for_server(mcp.list_servers()[0]))
            self.assertTrue(mcp.remove_server("fixture")["ok"])
            config_manager.update_config_values({"activepieces_mcp_url": "https://fixture.invalid/mcp"})
            mcp.register_server("activepieces", "streamable-http", "https://fixture.invalid/mcp", approved=False)
            with patch.object(mcp, "list_server_tools") as discovery:
                self.assertFalse(gateway.discover_activepieces_tools()["ok"])
                discovery.assert_not_called()

    def test_developer_connection_uses_ui_config(self):
        from core import dev_integrations
        from memory import config_manager
        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(dev_integrations, "tool_execution_blocked", return_value=False), \
                patch.object(dev_integrations, "audit_event"), patch("httpx.Client") as client:
            config_manager.update_config_values({"github_token": SECRET, "vercel_token": SECRET})
            mock = client.return_value.__enter__.return_value.get
            mock.return_value.status_code = 200
            mock.return_value.json.return_value = []
            self.assertTrue(dev_integrations.github_user_repos()["ok"])
            self.assertEqual(mock.call_args.kwargs["headers"]["Authorization"], "Bearer " + SECRET)
            mock.return_value.json.return_value = {"projects": []}
            self.assertTrue(dev_integrations.vercel_list_projects()["ok"])
            self.assertEqual(mock.call_args.kwargs["headers"]["Authorization"], "Bearer " + SECRET)

    def test_inflight_account_verification_cannot_restore_revoked_connection(self):
        from core import accounts_hub
        from memory import config_manager
        from unittest.mock import Mock
        import json

        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(accounts_hub, "audit_event"), patch.object(accounts_hub, "is_emergency_stopped", return_value=False), \
                patch("urllib.request.build_opener") as opener:
            accounts_hub.set_account_token("google_oauth_token", SECRET)
            reply = Mock()
            reply.status = 200
            def read(_n):
                accounts_hub.revoke_account_token("google_oauth_token")
                return json.dumps({"emailAddress": "fixture@example.invalid"}).encode()
            reply.read.side_effect = read
            opener.return_value.open.return_value.__enter__.return_value = reply
            r = accounts_hub.verify_account_connection("gmail")
            self.assertEqual(r["status"], "configuration_changed")
            self.assertFalse(r["ok"])
            self.assertNotIn("google_oauth_token", config_manager.load_api_keys())


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "Qt not installed")
class ConnectionsQtJourney(unittest.TestCase):
    def test_mcp_controls_stage_then_approve(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton
        from gui.ayat_hub import AyatControlCenter
        from core import mcp_registry as mcp, security_hub
        from memory import config_manager
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(mcp, "REG_FILE", Path(tmp) / "mcp.json"), patch.object(mcp, "audit_event"), \
                patch.object(security_hub, "tool_execution_blocked", return_value=False):
            hub = AyatControlCenter()
            hub._ensure_tab_built(13)
            page = hub._stack.widget(13)
            edits = {e.placeholderText(): e for e in page.findChildren(QLineEdit)}
            edits["New server name"].setText("fixture")
            edits["STDIO command or HTTPS MCP URL"].setText("https://fixture.invalid/mcp")
            edits["Remote bearer token (optional)"].setText(SECRET)
            for combo in page.findChildren(QComboBox):
                if combo.findText("streamable-http") >= 0:
                    combo.setCurrentText("streamable-http")
            buttons = {b.text(): b for b in page.findChildren(QPushButton)}
            buttons["REGISTER MCP"].click()
            self.assertFalse(mcp.list_servers()[0]["approved"])
            with patch.object(hub, "_confirm", return_value=True):
                buttons["APPROVE & ENABLE"].click()
                self.assertTrue(mcp.list_servers()[0]["approved"])
                buttons["DISABLE MCP"].click()
                self.assertFalse(mcp.list_servers()[0]["enabled"])
                buttons["REMOVE MCP"].click()
                self.assertFalse(mcp.list_servers())
            hub.deleteLater()
            app.processEvents()

    def test_qt_whatsapp_late_verification_discarded_after_disconnect(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtCore import Qt
        from PyQt6.QtTest import QTest
        from PyQt6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton, QTextEdit
        from gui.ayat_hub import AyatControlCenter
        from memory import config_manager
        from core import accounts_hub

        app = QApplication.instance() or QApplication([])
        started, release = threading.Event(), threading.Event()
        def slow_verify(_pid):
            started.set()
            release.wait(3)
            return {"ok": True, "status": "authenticated"}

        with tempfile.TemporaryDirectory() as tmp, patch.object(config_manager, "CONFIG_FILE", Path(tmp) / "keys.json"), \
                patch.object(accounts_hub, "audit_event"), patch.object(accounts_hub, "verify_account_connection", side_effect=slow_verify):
            hub = AyatControlCenter()
            hub.resize(980, 700)
            hub.show()
            try:
                hub.select_workspace("Connections")
                self.assertEqual(hub._nav.currentRow(), 10)
                app.processEvents()
                page = hub._stack.widget(10)
                combo = page.findChild(QComboBox)
                i = next(i for i in range(combo.count()) if combo.itemData(i)["id"] == "whatsapp_biz")
                combo.setCurrentIndex(i)
                app.processEvents()
                fields = {e.placeholderText(): e for e in page.findChildren(QLineEdit)}
                token = fields["Paste access token / API key"]
                self.assertEqual(token.echoMode(), QLineEdit.EchoMode.Password)
                QTest.keyClicks(token, SECRET)
                QTest.keyClicks(fields["WhatsApp Business account ID (not phone number)"], "12345")
                buttons = {b.text(): b for b in page.findChildren(QPushButton)}
                def click(name):
                    button = buttons[name]
                    page.ensureWidgetVisible(button)
                    app.processEvents()
                    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
                click("SAVE & VERIFY")
                self.assertTrue(started.wait(2))
                self.assertEqual(token.text(), "")
                with patch.object(hub, "_confirm", return_value=True):
                    click("DISCONNECT")
                self.assertNotIn("whatsapp_token", config_manager.load_api_keys())
                release.set()
                for _ in range(100):
                    app.processEvents()
                    if not hub._jobs:
                        break
                    QTest.qWait(10)
                self.assertFalse(hub._jobs)
                output = page.findChild(QTextEdit).toPlainText()
                self.assertIn("discarded", output)
                self.assertNotIn(SECRET, output)
            finally:
                release.set()
                hub.close()
                hub.deleteLater()
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
