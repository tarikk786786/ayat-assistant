"""Hub regressions; run with unittest or pytest. Qt checks require PyQt6."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch


class HubBackendTests(unittest.TestCase):
    def test_atomic_strict_settings_and_languages(self):
        from core.settings_service import update_settings, load_settings
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            saved = update_settings({"language_style": "urdu", "daily_briefing_enabled": "false",
                                     "tts_speed": 1.2}, path=path, strict=True)
            self.assertIs(saved["daily_briefing_enabled"], False)
            for invalid in ("perhaps", 2, None):
                with self.assertRaises(ValueError):
                    update_settings({"daily_briefing_enabled": invalid, "language_style": "hindi"},
                                    path=path, strict=True)
                self.assertEqual(saved, load_settings(path))
            for invalid in (float("nan"), float("inf"), True, None):
                with self.assertRaises(ValueError):
                    update_settings({"tts_speed": invalid}, path=path, strict=True)
            self.assertEqual(saved, load_settings(path))
            self.assertFalse(update_settings({"daily_briefing_enabled": "0"}, path=path, strict=True)["daily_briefing_enabled"])
            for language in ("hindi", "urdu", "hindustani"):
                self.assertEqual(update_settings({"language_style": language}, path=path, strict=True)
                                 ["language_style"], language)

    def test_briefing_legacy_and_new_opt_out(self):
        from memory import config_manager
        from core import voice_guard
        for legacy, current, expected in ((True, True, True), (False, True, False),
                                            (True, False, False), (False, False, False)):
            with patch.object(config_manager, "load_api_keys", return_value={"morning_brief_enabled": legacy}), \
                 patch.object(voice_guard, "get_personality_config", return_value={"daily_briefing_enabled": current}):
                self.assertEqual(config_manager.get_brief_enabled(), expected)

    def test_language_context(self):
        from core import voice_guard
        from core.settings_service import default_settings
        cfg = default_settings()
        cfg.update(language_style="urdu", mode="caring")
        with patch.object(voice_guard, "get_personality_config", return_value=cfg):
            self.assertIn("Preferred language style: Urdu", voice_guard.build_personality_context())
            self.assertIn("caring", voice_guard.build_personality_context())

    def test_profile_does_not_resample_ui_metrics(self):
        from core.resource_governor import get_resource_policy
        with patch("core.resource_governor.get_resource_snapshot", side_effect=AssertionError("unexpected sample")):
            for ram, mode in ((93, "ultra_low_power"), (86, "lightweight"), (78, "balanced"), (45, "performance")):
                policy = get_resource_policy("auto", snapshot={"system_ram_used_pct": ram, "system_cpu_pct": 10,
                                                               "system_ram_total_gb": 32})
                self.assertEqual(policy["mode"], mode)
            low = get_resource_policy("auto", snapshot={"system_ram_total_gb": 8, "system_ram_used_pct": 40})
            self.assertEqual(low["mode"], "lightweight")

    def test_nearby_source_selection_persists_and_validates(self):
        from core import nearby_alerts
        with tempfile.TemporaryDirectory() as folder, patch.object(nearby_alerts, "ALERTS_CFG_FILE", Path(folder) / "alerts.json"):
            nearby_alerts.update_alerts_selection("Bhubaneswar", ["weather", "news"])
            cfg = nearby_alerts.get_alerts_config()
            self.assertEqual(cfg["sources"], ["weather", "news"])
            self.assertEqual(cfg["city"], "Bhubaneswar")
            with self.assertRaises(ValueError):
                nearby_alerts.update_alerts_selection("Delhi", ["unknown"])
            self.assertEqual(nearby_alerts.get_alerts_config(), cfg)

    def test_monitor_refuses_duplicate_sync(self):
        from core import nearby_alerts
        monitor = nearby_alerts.AwarenessMonitor()
        with patch.object(nearby_alerts, "is_emergency_stopped", return_value=False):
            monitor._sync_lock.acquire()
            try:
                self.assertFalse(monitor.sync_now()["ok"])
            finally:
                monitor._sync_lock.release()
            monitor.set_interval(1800)
            self.assertEqual(monitor._interval_sec, 1800)
            self.assertFalse(monitor._running)

    def test_diagnostics_missing_parent_is_reported(self):
        from core.system_diagnostics import check_dependencies
        with patch("importlib.util.find_spec", side_effect=ModuleNotFoundError("optional parent absent")):
            results = check_dependencies()
        self.assertIn("google-genai", results)
        self.assertFalse(any(results.values()))

    def test_diagnostics_redaction(self):
        from core.hub_support import redact_diagnostics
        result = redact_diagnostics({"device_secret": "private", "token_present": True,
                                     "items": [{"api_key": "private", "url": "http://localhost/?key=private"}]})
        self.assertEqual(result["device_secret"], "[hidden]")
        self.assertTrue(result["token_present"])
        self.assertNotIn("private", str(result))


@unittest.skipUnless(importlib.util.find_spec("PyQt6"), "PyQt6 unavailable in this environment")
class HubQtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_all_sections_build_and_fit(self):
        from gui.ayat_hub import AyatControlCenter, SECTIONS
        from PyQt6.QtWidgets import QScrollArea
        hub = AyatControlCenter()
        hub.resize(840, 530)
        for idx in range(len(SECTIONS)):
            hub._ensure_tab_built(idx)
            self.assertIsInstance(hub._stack.widget(idx), QScrollArea)
        self.assertEqual(len(hub._tab_built), 18)
        self.assertFalse(hub._failed_tabs, hub._failed_tabs)
        hub._section_search.setText("calling")
        self.assertEqual(sum(not hub._nav.item(i).isHidden() for i in range(len(SECTIONS))), 1)
        hub.deleteLater()

    def test_worker_completion_and_duplicate_guard(self):
        from gui.ayat_hub import AyatControlCenter
        hub = AyatControlCenter()
        out = hub._out()
        gate = threading.Event()
        seen = []
        def work():
            gate.wait(2)
            return threading.get_ident()
        hub._run_async(out, work, on_result=lambda value: seen.append((value, threading.get_ident())))
        hub._run_async(out, lambda: "duplicate")
        self.assertEqual(len(hub._jobs), 1)
        gate.set()
        deadline = time.monotonic() + 3
        while hub._jobs and time.monotonic() < deadline:
            self.app.processEvents(); time.sleep(.01)
        self.assertFalse(hub._jobs)
        self.assertEqual(len(seen), 1)
        self.assertNotEqual(*seen[0])
        self.assertEqual(seen[0][1], threading.get_ident())
        hub.deleteLater()


if __name__ == "__main__":
    unittest.main()
