"""Dashboard regression: verify routing/labels without changing the brain."""
import importlib.util
import os
import unittest
from unittest.mock import patch

from gui.workspaces import WORKSPACES, display_state, microphone_status, section_matches, side_columns


class WorkspacePolicyTests(unittest.TestCase):
    def test_every_section_is_reachable_exactly_once(self):
        ids = [i for _, indices in WORKSPACES for i in indices]
        self.assertEqual(sorted(ids), list(range(18)))
        self.assertEqual(len(WORKSPACES), 6)
        self.assertTrue(section_matches(11, "Calling", "call", "Connections"))
        self.assertFalse(section_matches(11, "Calling", "call", "Security"))
        self.assertTrue(section_matches(11, "Calling", "call", None))

    def test_status_never_invents_capture(self):
        for state, muted, permissions, expected in [
            ("INITIALISING", False, {"mic_enabled": True}, "MIC ALLOWED"),
            ("LISTENING", False, {"mic_enabled": True}, "MIC LISTENING"),
            ("LISTENING", True, {"mic_enabled": True}, "MIC MUTED"),
            ("LISTENING", False, {"mic_enabled": False}, "MIC BLOCKED"),
            ("LISTENING", False, {}, "MIC BLOCKED"),
            ("LISTENING", False, {"mic_enabled": True, "emergency_stop_active": True}, "STOPPED"),
            ("SLEEPING", False, {"mic_enabled": True}, "MIC STANDBY"),
        ]:
            with self.subTest(state=state, permissions=permissions, muted=muted):
                self.assertEqual(microphone_status(state, muted, permissions)[0], expected)

    def test_core_and_header_share_display_state(self):
        self.assertEqual(display_state("SPEAKING", "MIC MUTED"), "SPEAKING")
        self.assertEqual(display_state("LISTENING", "MIC BLOCKED"), "MIC BLOCKED")
        self.assertEqual(display_state("LISTENING", "MIC MUTED"), "MUTED")
        self.assertEqual(display_state("SPEAKING", "STOPPED"), "STOPPED")

    def test_compact_and_tv_layout_policy(self):
        for w, h in [(820, 580), (980, 700), (1920, 1080), (3840, 2160)]:
            with self.subTest(w=w, h=h):
                left, right, _ = side_columns(w, h, False)
                self.assertGreaterEqual(w - left - right - 40, 300)
                _, focus_right, _ = side_columns(w, h, True)
                self.assertGreaterEqual(w - focus_right - 40, 300)


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "PyQt6 unavailable")
class NativeWorkspaceQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_workspace_controls_reuse_lazy_hub(self):
        from gui.ayat_hub import AyatControlCenter
        hub = AyatControlCenter()
        hub.show()
        try:
            for name, ids in WORKSPACES:
                with self.subTest(workspace=name):
                    hub.select_workspace(name)
                    self.assertEqual([i for i in range(18) if not hub._nav.item(i).isHidden()], list(ids))
                    self.assertIn(hub._nav.currentRow(), ids)
            hub._section_search.setText("zzzz no such section")
            self.assertFalse(hub._stack.isVisible())
            self.assertTrue(hub._no_sections.isVisible())
            hub.select_workspace(None)
            self.assertTrue(hub._stack.isVisible())
            self.assertEqual(sum(not hub._nav.item(i).isHidden() for i in range(18)), 18)
        finally:
            hub.close()
            hub.deleteLater()

    def test_direct_workspace_does_not_start_unrelated_sections(self):
        from gui.ayat_hub import AyatControlCenter
        with patch.object(AyatControlCenter, "_run_async"):
            hub = AyatControlCenter(workspace="Connections")
            try:
                self.assertEqual(hub._tab_built, {10})
                self.assertEqual(hub._section_count.text(), "5 SECTIONS")
                hub._section_search.setText("calling")
                self.assertEqual(hub._nav.currentRow(), 11)
                self.assertEqual(hub._section_count.text(), "1 SECTION")
                hub.select_workspace("Mission")
                self.assertEqual(hub._tab_built, {10, 11, 2})
                self.assertFalse(hub._section_search.text())
            finally:
                hub.close()
                hub.deleteLater()

    def test_hud_timer_stops_when_hidden(self):
        from gui.hud import HudCanvas
        hud = HudCanvas("")
        hud.show()
        self.app.processEvents()
        self.assertTrue(hud._tmr.isActive())
        hud.hide()
        self.app.processEvents()
        self.assertFalse(hud._tmr.isActive())
        hud.show()
        self.app.processEvents()
        self.assertTrue(hud._tmr.isActive())
        hud.close()
        hud.deleteLater()

    def test_dashboard_dispatch_and_tv_reuses_existing_widgets(self):
        from gui.window import MainWindow
        from PyQt6.QtWidgets import QPushButton
        with patch.object(MainWindow, "_check_config", return_value=True), \
             patch.object(MainWindow, "_warm_wake_state"), \
             patch.object(MainWindow, "_check_autostart", return_value=False), \
             patch.object(MainWindow, "_poll_apps"), \
             patch.object(MainWindow, "_start_boot"):
            win = MainWindow("")
            win.show()
            try:
                win.resize(980, 700)
                self.app.processEvents()
                self.assertTrue(win._right_panel.isVisible())
                original_hud = win.hud
                from core.quick_commands import parse
                for button in win._suggestions:
                    button.click()
                    draft = win._input.text()
                    self.assertIsNotNone(parse(draft))
                    self.assertFalse(win._suggestions[0].isEnabled())
                    win._draft_command("overwrite")
                    self.assertEqual(win._input.text(), draft)
                    win._input.clear()
                win._log.setPlainText("Test reply")
                self.assertIs(win._conversation.currentWidget(), win._log)
                win._log.clear()
                self.assertEqual(win._conversation.currentIndex(), 0)
                with patch.object(win, "_open_workspace") as opened:
                    button = next(b for b in win._workspace_bar.findChildren(QPushButton)
                                  if b.text() == "Mission")
                    button.click()
                    opened.assert_called_once_with("Mission")
                win._input.setText("retained")
                win._send()
                self.assertEqual(win._input.text(), "retained")
                win._permission_snapshot = {"mic_enabled": True, "emergency_stop_active": True}
                win._apply_state("LISTENING")
                self.assertEqual(win._state_chip._state, "STOPPED")
                self.assertEqual(win.hud.state, "STOPPED")
                self.assertFalse(win.hud.speaking)
                self.assertEqual(win._mic_status_lbl.text(), "STOPPED")
                win._tv_btn.click()
                self.app.processEvents()
                self.assertTrue(win._tv_mode)
                self.assertFalse(win._left_panel.isVisible())
                self.assertTrue(win._right_panel.isVisible())
                self.assertIs(win.hud, original_hud)
                win._tv_btn.click()
                self.app.processEvents()
                self.assertFalse(win._tv_mode)
                self.assertIs(win.hud, original_hud)
                self.assertTrue(win._left_panel.isVisible())
            finally:
                win.close()
                win.deleteLater()


if __name__ == "__main__":
    unittest.main()
