"""Call lifecycle regressions with no access to real users, PBX or push services."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock

import pytest
from core import call_manager as calls, livekit_calling, ntfy_notifier, asterisk_bridge


@pytest.fixture
def manager(tmp_path, monkeypatch):
    cm = calls.CallManager()
    monkeypatch.setattr(calls, "CALL_MANAGER", cm)
    monkeypatch.setattr(calls, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(calls, "POLICY_FILE", tmp_path / "policy.json")
    monkeypatch.setattr(calls, "audit_event", Mock())
    monkeypatch.setattr(calls, "is_permitted", lambda key: True)
    monkeypatch.setattr(calls, "is_emergency_stopped", lambda: False)
    monkeypatch.setattr(livekit_calling, "is_emergency_stopped", lambda: False)
    monkeypatch.setattr(livekit_calling, "_call_timestamps", [])
    monkeypatch.setattr(livekit_calling, "_recent_decisions", {})
    monkeypatch.setattr(livekit_calling, "get_livekit_status", lambda: {})
    monkeypatch.setattr("memory.config_manager.load_api_keys", lambda: {"asterisk_enabled": True})
    monkeypatch.setattr(asterisk_bridge, "ARI_CLIENT", Mock())
    monkeypatch.setattr(ntfy_notifier, "is_ntfy_configured", lambda: True)
    monkeypatch.setattr(ntfy_notifier, "send_ntfy", Mock(return_value={"ok": True}))
    calls.save_call_policy({"quiet_start_hour": 0, "quiet_end_hour": 0})
    yield cm
    cm.hang_up()


@pytest.mark.parametrize("mute,hold", [(True, False), (False, True), (True, True), (False, False)])
def test_preserve_privacy_on_reconnect(manager, mute, hold):
    cid = manager.start_call("incoming")["call_id"]
    manager.mark_connected(cid)
    if mute:
        manager.mute()
    if hold:
        manager.hold()
    manager.mark_reconnecting(cid)
    assert not manager.can_accept_audio()
    snap = manager.mark_connected(cid)["snapshot"]
    assert snap["muted"] == mute and snap["on_hold"] == hold
    assert manager.can_accept_audio() == (not mute and not hold)
    if hold:
        assert manager.resume()["snapshot"]["muted"] == mute
    assert manager.can_accept_audio() == (not mute)
    manager.hang_up()
    manager.start_call("incoming")
    assert manager.mark_connected()["snapshot"]["state"] == "ACTIVE"


def test_busy_never_dials_or_pushes(manager):
    manager.start_call("incoming")
    manager.mark_connected()
    assert not calls.notify_by_call(reason="busy")["ok"]
    asterisk_bridge.ARI_CLIENT.originate_to_mobile.assert_not_called()
    ntfy_notifier.send_ntfy.assert_not_called()
    assert not livekit_calling._call_timestamps


def test_concurrent_dials_reserve_one_slot(manager):
    ari = asterisk_bridge.ARI_CLIENT
    ari.originate_to_mobile.return_value = {"ok": True}
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda i: calls.notify_by_call(reason=str(i)), range(12)))
    assert sum(result["ok"] for result in results) == 1
    ari.originate_to_mobile.assert_called_once()
    assert len(livekit_calling._call_timestamps) == 1


def test_timeout_and_late_callbacks(manager, monkeypatch):
    monkeypatch.setattr("memory.config_manager.load_api_keys", lambda: {})
    calls.save_call_policy({"ring_timeout_sec": 1})
    pushed = Event()
    ntfy_notifier.send_ntfy.side_effect = lambda **kwargs: pushed.set()
    cid = calls.notify_by_call(reason="unanswered")["call_id"]
    assert pushed.wait(3)
    assert manager.snapshot()["state"] == "IDLE"
    assert calls.list_history()[0]["status"] == "MISSED"
    ntfy_notifier.send_ntfy.assert_called_once()
    new_id = manager.start_call("incoming")["call_id"]
    assert not manager.check_timeouts(cid)
    assert not manager.hang_up(call_id=cid)["ok"]
    assert not manager.mark_connected(cid)["ok"]
    assert manager.owns_call(new_id)


def test_first_answer_and_sip_cleanup(manager):
    ended = Event()
    ari = asterisk_bridge.ARI_CLIENT
    ari.hangup_channel.side_effect = lambda channel: ended.set()
    cid = manager.start_call("outgoing")["call_id"]
    assert manager.accept_call(cid, browser=True)["ok"]
    manager.attach_channel(cid, "first")
    assert ended.wait(2)
    ari.hangup_channel.assert_called_once_with("first")
    assert manager.connect_sip() is None
    assert manager.mark_connected(cid)["ok"]
    manager.hang_up()
    next_id = manager.start_call("outgoing")["call_id"]
    assert manager.connect_sip() == next_id
    assert not manager.accept_call(next_id, browser=True)["ok"]
    assert not manager.reject_call(call_id=next_id)["ok"]
    assert not manager.hang_up(call_id=cid)["ok"]


def test_call_preferences_and_emergency_stop(manager, monkeypatch):
    calls.save_call_policy({"quiet_start_hour": 0, "quiet_end_hour": 24})
    assert not calls.notify_by_call(reason="quiet")["ok"]
    calls.save_call_policy({"allow_ayat_outbound": False})
    assert not calls.notify_by_call(reason="manual", force=True)["ok"]
    monkeypatch.setattr(calls, "is_emergency_stopped", lambda: True)
    assert not calls.notify_by_call("emergencies", force=True)["ok"]
    asterisk_bridge.ARI_CLIENT.originate_to_mobile.assert_not_called()


def test_failed_ari_pushes_only_once(manager):
    asterisk_bridge.ARI_CLIENT.originate_to_mobile.return_value = {"ok": False}
    assert calls.notify_by_call(reason="offline")["ntfy_fallback"]["ok"]
    manager._deadline = 1.0
    assert manager.check_timeouts()
    ntfy_notifier.send_ntfy.assert_called_once()


def test_failed_history_write_cannot_keep_mic_open(manager, monkeypatch, tmp_path):
    monkeypatch.setattr(calls, "HISTORY_FILE", tmp_path)
    manager.start_call("incoming")
    manager.mark_connected()
    manager.hang_up()
    assert not manager.can_accept_audio() and not manager.is_active_or_connecting()


def test_browser_answer_while_loading_settings_prevents_dial(manager, monkeypatch):
    def load_after_answer():
        assert manager.accept_call(manager.snapshot()["call_id"], browser=True)["ok"]
        return {"asterisk_enabled": True}

    monkeypatch.setattr("memory.config_manager.load_api_keys", load_after_answer)
    assert calls.notify_by_call(reason="already answered")["ok"]
    asterisk_bridge.ARI_CLIENT.originate_to_mobile.assert_not_called()
