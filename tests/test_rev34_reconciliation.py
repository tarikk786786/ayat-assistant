"""Tests for Rev34 complete feature reconciliation and interactive Workbench controls."""
from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.reconcile_inventory import build_inventory  # noqa: E402

_HAS_QT = importlib.util.find_spec("PyQt6") is not None


class TestRev34Reconciliation(unittest.TestCase):
    def test_inventory_has_zero_missing_file_refs_and_accounts_all_modules(self):
        inv = build_inventory(ROOT)
        self.assertEqual(inv["missing_file_refs"], [], inv["missing_file_refs"])
        self.assertGreaterEqual(inv["disk_inventory"]["actions_count"], 20)
        self.assertGreaterEqual(inv["disk_inventory"]["plugins_count"], 2)
        self.assertGreaterEqual(inv["disk_inventory"]["providers_count"], 8)
        self.assertGreaterEqual(inv["domain_entries"], 25)
        # Truthful status tracking: broken dashboard must remain honestly marked.
        dash = next(e for e in inv["entries"] if "FastAPI dashboard" in e["feature"])
        self.assertEqual(dash["status"], "broken")

    @unittest.skipUnless(_HAS_QT, "PyQt6 not installed in this environment")
    def test_workbench_interactive_safe_calc_emits_real_events(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        from core.event_bus import EVENT_BUS
        from gui.live_workbench_panel import NativeLiveWorkbench

        EVENT_BUS.clear()
        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        wb = NativeLiveWorkbench()
        wb._calc_input.setText("(12+3)*4")
        ok_res = wb.run_safe_calc()
        self.assertTrue(ok_res["ok"])
        self.assertEqual(ok_res["result"], 60)
        self.assertIn("60", wb._status.text())

        wb._calc_input.setText("__import__('os')")
        bad_res = wb.run_safe_calc()
        self.assertFalse(bad_res["ok"])
        self.assertEqual(len(EVENT_BUS.query("Errors")), 1)
        self.assertGreaterEqual(len(EVENT_BUS.query("Past")), 1)
        wb.deleteLater()


if __name__ == "__main__":
    unittest.main()
