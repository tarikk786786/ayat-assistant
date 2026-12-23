"""
tools/test_asterisk_bridge.py — Automated verification for Asterisk AudioSocket,
PCM resampling, CallManager integration, config generation, and ntfy fallback.
"""
from __future__ import annotations

import socket
import tempfile
from contextlib import contextmanager
import sys
import time
import uuid
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@contextmanager
def isolated_calls():
    from core import asterisk_bridge as bridge, call_manager as calls
    from memory import config_manager as config
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with patch.object(bridge, "BASE_DIR", root), \
             patch.object(bridge, "ASTERISK_DIR", root / "asterisk"), \
             patch.object(config, "CONFIG_DIR", root), \
             patch.object(config, "CONFIG_FILE", root / "api_keys.json"), \
             patch.object(calls, "CALL_MANAGER", calls.CallManager()), \
             patch.object(calls, "HISTORY_FILE", root / "calls.json"), \
             patch.object(calls, "POLICY_FILE", root / "policy.json"), \
             patch.object(calls, "audit_event"), \
             patch.object(calls, "is_emergency_stopped", return_value=False), \
             patch("core.livekit_calling.is_emergency_stopped", return_value=False):
            yield


def test_resampling_and_framing() -> None:
    from core.asterisk_bridge import (
        KIND_AUDIO_8K,
        KIND_DTMF,
        KIND_HANGUP,
        KIND_UUID,
        pack_audiosocket_frame,
        resample_pcm16,
    )

    pcm8k = b"\x00\x10" * 160  # 20ms @ 8kHz = 320 bytes
    pcm16k = resample_pcm16(pcm8k, 8000, 16000)
    assert len(pcm16k) == 640, f"expected 640 bytes @ 16kHz, got {len(pcm16k)}"
    pcm24k = b"\x00\x08" * 480  # 20ms @ 24kHz = 960 bytes
    back8k = resample_pcm16(pcm24k, 24000, 8000)
    assert len(back8k) == 320, f"expected 320 bytes @ 8kHz, got {len(back8k)}"

    f_uuid = pack_audiosocket_frame(KIND_UUID, uuid.uuid4().bytes)
    assert len(f_uuid) == 19 and f_uuid[0] == KIND_UUID
    f_aud = pack_audiosocket_frame(KIND_AUDIO_8K, pcm8k)
    assert len(f_aud) == 323 and f_aud[0] == KIND_AUDIO_8K
    f_dtmf = pack_audiosocket_frame(KIND_DTMF, b"1")
    assert f_dtmf == b"\x03\x00\x011"
    f_end = pack_audiosocket_frame(KIND_HANGUP, b"")
    assert f_end == b"\x00\x00\x00"
    print("PASS  AudioSocket framing & 8k<->16k<->24k PCM16 resampling")


@isolated_calls()
def test_audiosocket_loopback_and_callmanager() -> None:
    from core.asterisk_bridge import (
        KIND_AUDIO_8K,
        KIND_HANGUP,
        KIND_UUID,
        AudioSocketServer,
        pack_audiosocket_frame,
    )
    from core.call_manager import CALL_MANAGER, CallState

    srv = AudioSocketServer(host="127.0.0.1", port=0)
    # Bind ephemeral port via a quick probe, then start on that port
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    srv.port = port

    received_inbound: list[bytes] = []
    srv.set_inbound_callback(received_inbound.append)
    srv.start()
    time.sleep(0.25)

    with patch("core.call_manager.is_permitted", return_value=True), \
         socket.create_connection(("127.0.0.1", port), timeout=3.0) as cli:
        cli.sendall(pack_audiosocket_frame(KIND_UUID, uuid.uuid4().bytes))
        time.sleep(0.15)
        assert CALL_MANAGER.snapshot()["state"] == CallState.ACTIVE.value, CALL_MANAGER.snapshot()

        # Send 20ms @ 8kHz inbound audio
        cli.sendall(pack_audiosocket_frame(KIND_AUDIO_8K, b"\x01\x02" * 160))
        # Push 20ms @ 24kHz outbound audio from AYAT
        srv.push_outbound_24k(b"\x10\x00" * 480)
        cli.settimeout(2.0)
        header = cli.recv(3)
        assert len(header) == 3 and header[0] == KIND_AUDIO_8K
        payload = cli.recv(320)
        assert len(payload) == 320
        cli.sendall(pack_audiosocket_frame(KIND_HANGUP, b""))

    time.sleep(0.2)
    srv.stop()
    assert len(received_inbound) >= 1 and len(received_inbound[0]) == 640
    assert CALL_MANAGER.snapshot()["state"] == CallState.IDLE.value
    print("PASS  AudioSocket TCP loopback <-> CallManager bidirectional 20ms audio")


@isolated_calls()
def test_asterisk_config_and_ntfy_fallback() -> None:
    from core.asterisk_bridge import ASTERISK_DIR, setup_asterisk_config
    from core.call_manager import CALL_MANAGER, notify_by_call

    res = setup_asterisk_config(enable=False)
    assert res["ok"] is True
    for fname in ("pjsip.conf", "extensions.conf", "ari.conf", "http.conf", "rtp.conf", "install_asterisk_wsl.sh"):
        assert (ASTERISK_DIR / fname).exists(), f"missing {fname}"

    pjsip_txt = (ASTERISK_DIR / "pjsip.conf").read_text(encoding="utf-8")
    assert "[1001]" in pjsip_txt and "[1002]" in pjsip_txt
    ext_txt = (ASTERISK_DIR / "extensions.conf").read_text(encoding="utf-8")
    assert "AudioSocket(" in ext_txt

    with patch("memory.config_manager.load_api_keys", return_value={"asterisk_enabled": True, "ntfy_topic": "ayat-test"}), \
         patch("core.asterisk_bridge.ARI_CLIENT.originate_to_mobile", return_value={"ok": False, "error": "Asterisk offline"}), \
         patch("core.ntfy_notifier.is_ntfy_configured", return_value=True), \
         patch("core.ntfy_notifier.send_ntfy", return_value={"ok": True, "status": 200}) as mock_ntfy:
        nres = notify_by_call(event_type="emergencies", reason="Urgent test alert", force=False)
        assert nres["ok"] is True
        assert nres["asterisk_ari"]["ok"] is False
        assert nres["ntfy_fallback"]["ok"] is True
        assert mock_ntfy.called

    CALL_MANAGER.hang_up("test cleanup")
    print("PASS  Asterisk config generation & automatic ntfy fallback on ARI failure")


if __name__ == "__main__":
    test_resampling_and_framing()
    test_audiosocket_loopback_and_callmanager()
    test_asterisk_config_and_ntfy_fallback()
    print("ALL_ASTERISK_BRIDGE_TESTS_PASSED")
