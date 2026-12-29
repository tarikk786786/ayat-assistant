"""Tests for Rev33 event bus, truthful feature registry, and upgraded Live Workbench."""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.event_bus import AyatEventBus, EVENT_SCHEMA, FILTER_CATEGORIES  # noqa: E402
from core.feature_registry import TRUTHFUL_STATES, get_feature_registry  # noqa: E402

_HAS_QT = importlib.util.find_spec("PyQt6") is not None


class TestRev33EventBusAndRegistry(unittest.TestCase):
    def test_event_bus_bounded_filters_redaction_and_pubsub(self):
        bus = AyatEventBus(max_events=20)
        received = []
        unsub = bus.subscribe(received.append)

        fake_tok = "Bearer " + "secret_" + "12345"
        e1 = bus.emit("LISTENING", source="mic", message="Listening started", request_id="r1")
        e2 = bus.emit("AWAITING_APPROVAL", source="mcp", message="Confirm call", task_id="t1")
        e3 = bus.emit("FAILED", source="gemini", error=f"401 {fake_tok}")
        e4 = bus.emit("COMPLETED", source="voice", message="Done")

        self.assertEqual(e1["schema"], EVENT_SCHEMA)
        self.assertEqual(len(received), 4)
        self.assertNotIn("secret_12345", e3["error"])
        self.assertEqual(len(bus.query("Live")), 1)
        self.assertEqual(len(bus.query("Required")), 1)
        self.assertEqual(len(bus.query("Errors")), 1)
        self.assertEqual(len(bus.query("Past")), 1)
        self.assertEqual(e2["category"], "Required")
        self.assertEqual(e4["state"], "COMPLETED")

        unsub()
        for i in range(25):
            bus.emit("PROGRESS_UPDATED", source="worker", message=f"tick {i}", progress=i / 25)
        self.assertEqual(len(received), 4)  # unsubscribed cleanly
        self.assertEqual(bus.stats()["buffered"], 20)  # strictly bounded

        with self.assertRaises(ValueError):
            bus.emit("NOT_A_REAL_STATE")

    def test_feature_registry_truthful_states_and_stop_fence(self):
        with mock.patch("core.security_hub.is_emergency_stopped", return_value=False):
            rows = get_feature_registry()
            self.assertGreaterEqual(len(rows), 15)
            for row in rows:
                self.assertIn(row["state"], TRUTHFUL_STATES)
                self.assertIn("ui_location", row)
                self.assertIn("backend", row)

        with mock.patch("core.security_hub.is_emergency_stopped", return_value=True):
            stopped = {r["id"]: r["state"] for r in get_feature_registry()}
            self.assertEqual(stopped["native_hud"], "available")
            self.assertEqual(stopped["accounts_oauth"], "offline")
            self.assertEqual(stopped["omniroute_router"], "offline")

    @unittest.skipUnless(_HAS_QT, "PyQt6 not installed in this environment")
    def test_live_workbench_has_10_filters_6_tabs_and_process_metrics(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        from gui.live_workbench_panel import NativeLiveWorkbench, _process_footprint

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        wb = NativeLiveWorkbench()
        self.assertEqual(wb._tabs.count(), 6)
        self.assertEqual(wb._event_filter.count(), len(FILTER_CATEGORIES))
        fp = _process_footprint()
        self.assertIn("ayat_rss_mib", fp)
        self.assertIn("system_total_mib", fp)
        wb.deleteLater()


if __name__ == "__main__":
    unittest.main()
