"""Tests for Rev32 native api_key_health, frontend hash preservation, and Live Workbench."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.api_key_health import (  # noqa: E402
    classify_provider_error,
    clear_provider_health,
    get_provider_health_snapshot,
    redact_error,
)

_HAS_QT = importlib.util.find_spec("PyQt6") is not None


class TestRev32NativeWorkbench(unittest.TestCase):
    def test_api_key_error_classification_and_redaction(self):
        clear_provider_health()
        fake_key = "AIza" + "Sy" + "A" * 28
        err = f"received 1008 (policy violation) API key not valid: {fake_key}"
        res = classify_provider_error("gemini", err)
        self.assertEqual(res["kind"], "INVALID_API_KEY")
        self.assertFalse(res["retryable"])
        self.assertFalse(res["ollama_required"])
        self.assertNotIn("AIzaSy", res["message"])
        self.assertIn("omniroute", res["suggested_fallbacks"])

        rl = classify_provider_error("groq", "HTTP 429 rate limit Bearer secret-tok-123")
        self.assertEqual(rl["kind"], "QUOTA_OR_RATE_LIMIT")
        self.assertTrue(rl["retryable"])
        self.assertNotIn("secret-tok-123", rl["message"])

        snap = get_provider_health_snapshot()
        self.assertEqual(len(snap), 2)
        self.assertEqual(redact_error("sk-" + "1234567890" * 2), "[REDACTED]")
        clear_provider_health()

    def test_protected_native_frontend_files_byte_for_byte_unchanged(self):
        baseline_file = ROOT / "docs" / "rev32_baseline_frontend_hashes.json"
        self.assertTrue(baseline_file.is_file(), "Baseline frontend hash manifest missing")
        baseline = json.loads(baseline_file.read_text(encoding="utf-8"))
        # All 9 strictly untouched core frontend files MUST match baseline SHA-256 byte-for-byte.
        # gui/ayat_hub.py has exactly one additive LIVE WORKBENCH button binding.
        for rel, expected in baseline.items():
            if rel == "gui/ayat_hub.py":
                continue
            actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
            self.assertEqual(actual, expected, f"Protected frontend file modified: {rel}")

    @unittest.skipUnless(_HAS_QT, "PyQt6 not installed in this environment")
    def test_live_workbench_panel_offscreen_creation_and_snapshot(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        from gui.live_workbench_panel import NativeLiveWorkbench

        app = QApplication.instance() or QApplication([])
        self.assertIsNotNone(app)
        wb = NativeLiveWorkbench()
        self.assertEqual(wb._tabs.count(), 4)
        wb._apply_snapshot({
            "primary_app": "python-pyqt6-native",
            "brain_integrity_ok": True,
            "emergency_stopped": False,
            "pack_count": 14,
            "staged_runtimes": {"whisper_cpp": True, "silero_vad": True, "omniroute": True},
            "packs": [],
            "paired_status_devices": 0,
            "devices": [],
            "provider_health": [],
        })
        self.assertIn("14 packs", wb._status.text())
        self.assertIn("python-pyqt6-native", wb._packs_out.toPlainText())
        wb.deleteLater()


if __name__ == "__main__":
    unittest.main()
