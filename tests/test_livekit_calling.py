"""
Tests for hardened LiveKit calling: cryptographic device auth, server-side one-time
approval tickets, strict command allowlist/schema, replay protection, emergency stop,
and proactive P0-P3 decision policy.
"""
from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_livekit_pairing_crypto_auth_revocation_and_token(tmp_path):
    from core import livekit_calling as lk

    dev_file = tmp_path / "paired_devices.json"
    with (
        patch.object(lk, "DEVICES_FILE", dev_file),
        patch.object(lk, "get_livekit_config", return_value={"url": "wss://lk.example.com", "api_key": "devkey", "api_secret": "supersecretkey123456"}),
    ):
        paired = lk.pair_mobile_device("Tarik Phone", "android")
        assert paired["ok"] is True
        dev_id, dev_secret = paired["device_id"], paired["device_secret"]

        # Guessing device_id without secret MUST fail
        bad = lk.issue_livekit_token(dev_id, room_name="ayat-room-1", device_secret="wrong-secret")
        assert bad["ok"] is False

        tok = lk.issue_livekit_token(dev_id, room_name="ayat-room-1", device_secret=dev_secret, ttl_sec=180)
        assert tok["ok"] is True and tok["audio_only"] is True
        payload = json.loads(base64.urlsafe_b64decode(tok["token"].split(".")[1] + "=="))
        assert payload["sub"] == dev_id
        assert payload["video"]["room"] == "ayat-room-1"

        # Revocation immediately blocks new tokens
        assert lk.revoke_mobile_device(dev_id)["ok"] is True
        assert lk.issue_livekit_token(dev_id, room_name="ayat-room-1", device_secret=dev_secret)["ok"] is False


def test_livekit_remote_command_tickets_allowlist_and_replay(tmp_path):
    from core import livekit_calling as lk
    from core.security_hub import reset_emergency_stop, trigger_emergency_stop

    dev_file = tmp_path / "paired_devices.json"
    with patch.object(lk, "DEVICES_FILE", dev_file):
        paired = lk.pair_mobile_device("Tarik iPhone", "ios")
        dev_id, dev_secret = paired["device_id"], paired["device_secret"]

        # Unlisted command rejected
        r_bad = lk.verify_remote_command(dev_id, "nonce-a1111111", "arbitrary_shell", device_secret=dev_secret)
        assert r_bad["ok"] is False and "allowlist" in r_bad["error"]

        # Read-only allowed once; replay rejected
        r1 = lk.verify_remote_command(dev_id, "nonce-b1111111", "local_news", device_secret=dev_secret, args={"city": "Balasore"})
        assert r1["ok"] is True
        r_rep = lk.verify_remote_command(dev_id, "nonce-b1111111", "local_news", device_secret=dev_secret, args={"city": "Balasore"})
        assert r_rep["ok"] is False and "Replay" in r_rep["error"]

        # Invalid param type rejected
        r_typ = lk.verify_remote_command(dev_id, "nonce-c1111111", "local_news", device_secret=dev_secret, args={"city": 123})
        assert r_typ["ok"] is False

        # Consequential command requires exact server-side one-time approval ticket
        args_mail = {"to": "t@example.com", "subject": "Hi", "body": "Hello"}
        assert lk.verify_remote_command(dev_id, "nonce-d1111111", "send_email", device_secret=dev_secret, args=args_mail)["ok"] is False
        tkt = lk.create_approval_ticket(dev_id, "send_email", args_mail)["ticket_id"]

        # Ticket bound to exact args (tampered args rejected)
        tampered = {"to": "attacker@evil.com", "subject": "Hi", "body": "Hello"}
        assert lk.verify_remote_command(dev_id, "nonce-e1111111", "send_email", device_secret=dev_secret, args=tampered, approval_ticket=tkt)["ok"] is False

        # Exact match succeeds once; reuse fails
        assert lk.verify_remote_command(dev_id, "nonce-f1111111", "send_email", device_secret=dev_secret, args=args_mail, approval_ticket=tkt)["ok"] is True
        assert lk.verify_remote_command(dev_id, "nonce-g1111111", "send_email", device_secret=dev_secret, args=args_mail, approval_ticket=tkt)["ok"] is False

        # Emergency stop blocks commands
        trigger_emergency_stop("livekit_test")
        try:
            assert lk.verify_remote_command(dev_id, "nonce-h1111111", "local_news", device_secret=dev_secret)["ok"] is False
        finally:
            reset_emergency_stop()


def test_proactive_call_decision_respects_policy_and_limits():
    from core import livekit_calling as lk

    lk._recent_decisions.clear()
    lk._call_timestamps.clear()

    # Opt-out blocks even P0
    with patch("core.call_manager.get_call_policy", return_value={"allow_ayat_outbound": False}):
        assert lk.evaluate_proactive_call("P0", "emergencies", "alert-optout")["action"] == "notify"

    # Disabled trigger blocks call
    with patch("core.call_manager.get_call_policy", return_value={"allow_ayat_outbound": True, "triggers": {"reminders": False}}):
        assert lk.evaluate_proactive_call("P1", "reminders", "drink-water")["action"] == "notify"

    # Unverified P0 downgraded to notify
    with patch("core.call_manager.get_call_policy", return_value={"allow_ayat_outbound": True, "max_calls_per_hour": 2}):
        assert lk.evaluate_proactive_call("P0", "verified_alerts", "rumor-1", verified=False)["action"] == "notify"
        assert lk.evaluate_proactive_call("P0", "emergencies", "cyclone-1", verified=True)["action"] == "call"
        assert lk.evaluate_proactive_call("P0", "emergencies", "cyclone-1", verified=True)["action"] == "suppressed_duplicate"
        assert lk.evaluate_proactive_call("P0", "emergencies", "cyclone-2", verified=True)["action"] == "call"
        # 3rd call in hour capped by max_calls_per_hour=2
        assert lk.evaluate_proactive_call("P0", "emergencies", "cyclone-3", verified=True)["action"] == "notify"
        assert lk.evaluate_proactive_call("P3", "daily_briefing", "minor-update")["action"] == "defer_briefing"
