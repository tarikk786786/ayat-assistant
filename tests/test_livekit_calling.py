"""
Tests for LiveKit personal calling, proactive P0-P3 decision engine,
device pairing/revocation, short-lived JWTs, replay protection, and emergency stop.
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_livekit_pairing_revocation_and_short_lived_token(tmp_path):
    from core import livekit_calling as lk

    dev_file = tmp_path / "paired_devices.json"
    with (
        patch.object(lk, "DEVICES_FILE", dev_file),
        patch.object(lk, "get_livekit_config", return_value={"url": "wss://lk.example.com", "api_key": "devkey", "api_secret": "supersecretkey123456"}),
    ):
        paired = lk.pair_mobile_device("Tarik Phone", "android")
        assert paired["ok"] is True
        dev_id = paired["device_id"]

        tok = lk.issue_livekit_token(dev_id, room_name="ayat-room-1", ttl_sec=180)
        assert tok["ok"] is True and tok["audio_only"] is True
        parts = tok["token"].split(".")
        assert len(parts) == 3
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + "=="))
        assert payload["sub"] == dev_id
        assert payload["video"]["room"] == "ayat-room-1"
        assert payload["video"]["roomJoin"] is True

        # Revocation immediately blocks new tokens
        rev = lk.revoke_mobile_device(dev_id)
        assert rev["ok"] is True
        tok2 = lk.issue_livekit_token(dev_id, room_name="ayat-room-1")
        assert tok2["ok"] is False


def test_livekit_remote_command_replay_approval_and_emergency_stop(tmp_path):
    from core import livekit_calling as lk
    from core.security_hub import reset_emergency_stop, trigger_emergency_stop

    dev_file = tmp_path / "paired_devices.json"
    with patch.object(lk, "DEVICES_FILE", dev_file):
        dev_id = lk.pair_mobile_device("Tarik iPhone", "ios")["device_id"]

        # Read-only command succeeds once, replay fails
        r1 = lk.verify_remote_command(dev_id, "nonce-12345678", "local_news")
        assert r1["ok"] is True
        r_rep = lk.verify_remote_command(dev_id, "nonce-12345678", "local_news")
        assert r_rep["ok"] is False and "Replay" in r_rep["error"]

        # Consequential command requires approval
        r_need = lk.verify_remote_command(dev_id, "nonce-22345678", "send_email", approved=False)
        assert r_need["ok"] is False and r_need.get("requires_approval") is True
        r_ok = lk.verify_remote_command(dev_id, "nonce-32345678", "send_email", approved=True)
        assert r_ok["ok"] is True

        # Emergency stop blocks all remote commands
        trigger_emergency_stop("livekit_test")
        try:
            r_es = lk.verify_remote_command(dev_id, "nonce-42345678", "local_news")
            assert r_es["ok"] is False and "Emergency stop" in r_es["error"]
        finally:
            reset_emergency_stop()


def test_proactive_call_decision_engine():
    from core import livekit_calling as lk

    # Unverified P0 is downgraded to P2 notify (never treat unverified news as emergency)
    d_unv = lk.evaluate_proactive_call("P0", "verified_alerts", "rumor-1", verified=False)
    assert d_unv["action"] == "notify"

    # Verified P0 triggers call, duplicate suppressed immediately after
    d1 = lk.evaluate_proactive_call("P0", "emergencies", "cyclone-warning-balasore", verified=True)
    assert d1["action"] == "call"
    d_dup = lk.evaluate_proactive_call("P0", "emergencies", "cyclone-warning-balasore", verified=True)
    assert d_dup["action"] == "suppressed_duplicate"

    # P3 defers to briefing
    d3 = lk.evaluate_proactive_call("P3", "daily_briefing", "minor-update", verified=True)
    assert d3["action"] == "defer_briefing"
