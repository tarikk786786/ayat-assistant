"""
Regression tests for all 6 independent audit P0/P1 failures on commit aac54ee.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_p0_1_emergency_stop_blocks_all_calls_and_transitions():
    from core.call_manager import CallManager, notify_by_call
    from core.security_hub import reset_emergency_stop, trigger_emergency_stop

    cm = CallManager()
    trigger_emergency_stop("audit_p0_1")
    try:
        assert cm.start_call(direction="incoming")["ok"] is False
        assert cm.start_call(direction="outgoing")["ok"] is False
        assert cm.accept_call()["ok"] is False
        assert cm.resume()["ok"] is False
        assert cm.unmute()["ok"] is False
        assert cm.mark_connected()["ok"] is False
        assert notify_by_call("emergencies", "test", force=True)["ok"] is False
    finally:
        reset_emergency_stop()


def test_p0_5_settings_strict_boolean_parsing(tmp_path):
    from core import settings_service as ss

    cfg = tmp_path / "settings.json"
    res = ss.update_settings({"camera_enabled": "false", "islamic_greetings": "true", "continuous_mode": "0"}, path=cfg, strict=True)
    assert res["camera_enabled"] is False
    assert res["islamic_greetings"] is True
    assert res["continuous_mode"] is False

    with pytest.raises(ValueError, match="Invalid boolean"):
        ss.update_settings({"camera_enabled": "maybe"}, path=cfg, strict=True)

    with patch.object(ss, "SETTINGS_FILE", cfg):
        assert ss.load_settings()["camera_enabled"] is False


def test_emergency_stop_non_recursive_and_no_tmp_leak():
    import core.security_hub as sh
    from core.call_manager import CALL_MANAGER, CallState

    tmp_dir = sh.PERMS_FILE.parent
    before = set(tmp_dir.glob("permissions-*.tmp"))
    calls = 0
    orig_save = sh._save_perms

    def counting_save(data):
        nonlocal calls
        calls += 1
        return orig_save(data)

    with patch.object(sh, "_save_perms", side_effect=counting_save):
        sh.trigger_emergency_stop("regression_non_recursive")
    try:
        assert calls == 1, f"Expected 1 save, got {calls} (possible recursion)"
        assert CALL_MANAGER._state == CallState.IDLE
        after = set(tmp_dir.glob("permissions-*.tmp"))
        assert not (after - before), f"Leaked tmp files: {sorted(p.name for p in after - before)}"
        # Calling CallManager.emergency_stop() directly must also stay non-recursive
        calls = 0
        with patch.object(sh, "_save_perms", side_effect=counting_save):
            res = CALL_MANAGER.emergency_stop()
        assert res["ok"] is True
        assert calls == 1
    finally:
        sh.reset_emergency_stop()
