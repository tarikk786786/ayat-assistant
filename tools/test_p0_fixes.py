"""
tools/test_p0_fixes.py — Verification suite for P0.1, P0.2, P0.3, P0.4, P0.5.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np


def test_p01_git_untracked():
    out = subprocess.check_output(
        [
            "git",
            "ls-files",
            "config/api_keys.json",
            "config/audit_log.jsonl",
            "config/owner_voiceprint.json",
            "memory/call_history.json",
        ],
        cwd=str(ROOT),
        text=True,
    ).strip()
    assert out == "", f"Sensitive files still tracked by git: {out}"


def test_p02_emergency_mic_mute():
    from core.security_hub import (
        is_permitted,
        reset_emergency_stop,
        set_permission,
        trigger_emergency_stop,
    )
    from core.wake_word import WakeWordDetector

    prev = is_permitted("mic_enabled")
    det = WakeWordDetector(on_detect=lambda: None)
    det._running = True
    try:
        trigger_emergency_stop("p0_test")
        assert is_permitted("mic_enabled") is False
        det.feed(np.ones(1280, dtype=np.int16) * 500)
        assert det._queue.qsize() == 0, "WakeWordDetector queued audio during emergency mute!"
    finally:
        reset_emergency_stop()
        set_permission("mic_enabled", prev)


def test_p04_nearby_signal_and_sources():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from gui.ayat_hub import AyatControlCenter
    from core.nearby_alerts import fetch_nearby_news_and_alerts
    import inspect

    app = QApplication.instance() or QApplication([])
    hub = AyatControlCenter()
    from unittest.mock import patch
    from PyQt6.QtWidgets import QPushButton
    from core.nearby_alerts import AWARENESS_MONITOR

    with patch.object(hub, "_run_async") as dispatch:
        hub._ensure_tab_built(12)
        status = next(b for b in hub.findChildren(QPushButton) if b.text() == "MONITOR STATUS")
        dispatch.reset_mock()
        status.click()
        dispatch.assert_called_once()
        assert dispatch.call_args.args[1] == AWARENESS_MONITOR.status
    sig = inspect.signature(fetch_nearby_news_and_alerts)
    assert "sources" in sig.parameters, "fetch_nearby_news_and_alerts missing sources filter"
    hub.close()


def test_p05_brain_integrity_lf_normalized():
    from core.security_hub import verify_brain_integrity

    res = verify_brain_integrity()
    assert res.get("ok") is True, f"Brain integrity check failed: {res}"


if __name__ == "__main__":
    test_p01_git_untracked()
    print("PASS: P0.1 git untracked")
    test_p02_emergency_mic_mute()
    print("PASS: P0.2 emergency mic mute")
    test_p04_nearby_signal_and_sources()
    print("PASS: P0.4 nearby Qt signal & source filter")
    test_p05_brain_integrity_lf_normalized()
    print("PASS: P0.5 brain integrity LF-normalized")
    print("ALL_P0_TESTS_PASSED")
