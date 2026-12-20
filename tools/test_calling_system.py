"""
tools/test_calling_system.py — Automated unit & ASGI integration tests for AYAT's
two-way calling system (CallManager, DashboardServer REST + /ws/call-audio,
token/replay/rate security, reconnect, history, policy, and telecom adapters).
"""
from __future__ import annotations

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_call_manager_lifecycle_and_security():
    from core.call_manager import CallManager, CallState, MAX_AUDIO_FRAME_BYTES

    cm = CallManager()
    assert cm.snapshot()["state"] == CallState.IDLE.value

    # All 11 required states exist
    required = {
        "IDLE", "DIALING", "RINGING", "CONNECTING", "ACTIVE",
        "MUTED", "ON_HOLD", "RECONNECTING", "ENDED", "MISSED", "FAILED",
    }
    assert required.issubset({s.value for s in CallState})

    # Start incoming call & duplicate rejection
    r1 = cm.start_call(direction="incoming", reason="Test call")
    assert r1["ok"] is True
    assert cm.snapshot()["state"] == "CONNECTING"
    dup = cm.start_call(direction="incoming", reason="Duplicate")
    assert dup["ok"] is False

    # Token verification + replay protection
    tok = r1["call_token"]
    ok1, cid = cm.verify_call_token(tok, consume_nonce=True)
    assert ok1 is True and cid == r1["call_id"]
    ok2, _ = cm.verify_call_token(tok, consume_nonce=True)
    assert ok2 is False  # replay rejected

    # Frame size limit
    assert cm.check_audio_frame(b"\x01\x02" * 160) is True
    assert cm.check_audio_frame(b"\x01" * (MAX_AUDIO_FRAME_BYTES + 1)) is False

    # Accept -> Mute -> Unmute -> Hold -> Resume -> Reconnecting -> Connected -> Hangup
    assert cm.accept_call()["ok"] is True
    assert cm.can_accept_audio() is True
    assert cm.mute()["snapshot"]["state"] == "MUTED"
    assert cm.can_accept_audio() is False
    assert cm.unmute()["snapshot"]["state"] == "ACTIVE"
    assert cm.hold()["snapshot"]["state"] == "ON_HOLD"
    assert cm.resume()["snapshot"]["state"] == "ACTIVE"
    assert cm.mark_reconnecting()["snapshot"]["state"] == "RECONNECTING"
    assert cm.mark_connected()["snapshot"]["state"] == "ACTIVE"
    assert cm.hang_up()["snapshot"]["state"] == "IDLE"
    assert cm.can_accept_audio() is False

    # Outgoing AYAT-to-phone call + reject + callback
    out = cm.start_call(direction="outgoing", reason="Reminder call")
    assert out["ok"] is True and cm.snapshot()["state"] == "RINGING"
    assert cm.reject_call()["snapshot"]["state"] == "IDLE"
    cb = cm.request_callback("Callback test")
    assert cb["ok"] is True
    cm.emergency_stop()
    assert cm.snapshot()["state"] == "IDLE"

    # Reset emergency stop so subsequent tests can run
    from core.security_hub import reset_emergency_stop
    reset_emergency_stop()
    print("PASS  CallManager 11-state lifecycle, tokens, replay, duplicate rejection & emergency stop")


def test_telecom_adapters_and_history():
    from core.call_manager import clear_history, delete_history_entry, get_call_policy, list_history, save_call_policy
    from core.telecom_adapters import get_telecom_adapters

    adapters = {a["id"]: a for a in get_telecom_adapters()}
    assert adapters["in_app_ws"]["enabled"] is True
    assert adapters["whatsapp_calling"]["enabled"] is False
    assert adapters["sip_voip"]["enabled"] is False
    assert adapters["asterisk"]["enabled"] is False

    pol = get_call_policy()
    assert pol["recording_consent"] is False
    assert pol["transcript_retention"] is False
    save_call_policy({"ring_timeout_sec": 25})
    assert get_call_policy()["ring_timeout_sec"] == 25

    hist = list_history()
    assert len(hist) >= 1
    assert hist[0].get("summary", "") == ""  # no transcript stored by default
    cid = hist[0]["call_id"]
    assert delete_history_entry(cid) is True
    clear_history()
    print("PASS  telecom adapters disabled-by-default, policy & privacy-first call history")


def test_dashboard_rest_and_websocket():
    from fastapi.testclient import TestClient
    from core.call_manager import CALL_MANAGER
    from dashboard.server import DashboardServer

    srv = DashboardServer()
    client = TestClient(srv.app)

    # Unauthorized blocked
    assert client.get("/api/call/state").status_code == 401

    # Pair via one-time key
    key = srv.new_key()
    auth = client.post("/login", json={"pin": key})
    assert auth.status_code == 200, auth.text
    token = auth.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Start -> Accept -> Mute -> Hangup via REST
    st = client.post("/api/call/start", json={"direction": "incoming", "reason": "API test"}, headers=headers)
    assert st.status_code == 200
    call_token = st.json()["call_token"]

    assert client.post("/api/call/accept", headers=headers).status_code == 200
    assert client.post("/api/call/mute", headers=headers).json()["snapshot"]["state"] == "MUTED"
    assert client.post("/api/call/unmute", headers=headers).json()["snapshot"]["state"] == "ACTIVE"
    assert client.get("/api/call/adapters", headers=headers).status_code == 200
    assert client.get("/api/call/policy", headers=headers).status_code == 200

    # Bidirectional /ws/call-audio test
    with client.websocket_connect(f"/ws/call-audio?token={token}&call_token={call_token}") as ws:
        # Phone -> AYAT
        import time as _t
        sample_in = b"\x10\x00" * 160
        ws.send_bytes(sample_in)
        _t.sleep(0.05)
        queued = srv._phone_audio_queue.get_nowait()
        assert queued["data"] == sample_in

        # AYAT -> Phone
        sample_out = b"\x20\x00" * 240
        srv.push_phone_outbound_audio(sample_out)
        got = ws.receive_bytes()
        assert got == sample_out

    # Disconnect moved active call to RECONNECTING, hangup returns to IDLE
    assert CALL_MANAGER.snapshot()["state"] in ("RECONNECTING", "IDLE")
    client.post("/api/call/hangup", headers=headers)
    assert CALL_MANAGER.snapshot()["state"] == "IDLE"
    print("PASS  DashboardServer REST APIs & bidirectional /ws/call-audio PCM streaming")


if __name__ == "__main__":
    test_call_manager_lifecycle_and_security()
    test_telecom_adapters_and_history()
    test_dashboard_rest_and_websocket()
    print("ALL_CALLING_TESTS_PASSED")
