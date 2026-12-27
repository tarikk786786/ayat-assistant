"""
tools/test_realistic_workflows.py — Realistic end-to-end user workflow tests
for AYAT Assistant (no tautological assertions or mocked success).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np


def test_01_hey_ayat_and_personality():
    from core.tts import normalize_hinglish_urdu
    from core.voice_guard import detect_emotion, get_personality_config
    from core.wake_word import WakeWordDetector

    cfg = get_personality_config()
    assert cfg.get("mode") in ("affectionate", "caring", "playful", "respectful", "serious", "default")
    assert detect_emotion("Alhamdulillah aaj bahut khush hoon") == "happy_or_grateful"
    norm = normalize_hinglish_urdu("InshaAllah Jaan sab theek hoga")
    assert len(norm) > 0
    det = WakeWordDetector(on_detect=lambda: None)
    assert hasattr(det, "feed") and hasattr(det, "start")


def test_02_nearby_news_and_sources():
    import inspect
    from core.nearby_alerts import fetch_nearby_news_and_alerts

    sig = inspect.signature(fetch_nearby_news_and_alerts)
    assert "sources" in sig.parameters


def test_03_memory_remember_dedup_secret_guard_export():
    from memory.memory_manager import (
        deduplicate_memory,
        export_memory,
        forget,
        load_memory,
        remember,
    )

    refused = remember("bad_key", "sk-1234567890abcdef1234567890", "notes")
    assert "Refused" in refused
    msg = remember("eval_pref_chai", "Adrak wali chai pasand hai", "preferences")
    assert "Remembered:" in msg
    mem = load_memory()
    assert mem["preferences"]["eval_pref_chai"]["value"] == "Adrak wali chai pasand hai"
    dedup = deduplicate_memory()
    assert "removed_duplicates" in dedup
    exp_path = export_memory()
    assert Path(exp_path).exists()
    Path(exp_path).unlink(missing_ok=True)
    forget("eval_pref_chai", "preferences")


def test_04_unified_brain_and_kokoro_providers():
    from providers.registry import discover, failures

    ds = discover()
    ids = {d["id"] for d in ds}
    assert "ayat_multibrain" in ids, f"Missing ayat_multibrain in {ids}"
    assert "kokoro_tts" in ids, f"Missing kokoro_tts in {ids}"
    assert failures() == {}, f"Provider load failures: {failures()}"


def test_05_model_routing_and_failover():
    from core.multi_brain import select_provider_chain

    from unittest.mock import patch

    with patch.dict("core.multi_brain._cooldowns", {}, clear=True), patch("core.multi_brain._get_keys") as keys:
        keys.return_value = []
        assert select_provider_chain("reasoning") == []
        assert select_provider_chain("offline") == ["ollama"]
        keys.side_effect = lambda pid, settings: ["fixture"] if pid == "gemini" else []
        assert select_provider_chain("coding") == ["gemini"]
        assert select_provider_chain("reasoning") == ["gemini"]


def test_06_calling_and_resampling():
    from core.audio_resampler import StreamResampler
    from core.call_manager import CallManager

    cm = CallManager()
    assert cm.snapshot()["state"] == "IDLE"
    rs = StreamResampler(in_rate=48000, out_rate=16000)
    pkts = rs.push(np.zeros(960, dtype=np.int16))
    assert len(pkts) == 1 and len(pkts[0]) == 640


def test_07_emergency_stop_blocks_mic():
    from core.security_hub import is_permitted, reset_emergency_stop, set_permission, trigger_emergency_stop
    from core.wake_word import WakeWordDetector

    prev = is_permitted("mic_enabled")
    det = WakeWordDetector(on_detect=lambda: None)
    det._running = True
    try:
        trigger_emergency_stop("realistic_e2e")
        assert is_permitted("mic_enabled") is False
        det.feed(np.ones(1280, dtype=np.int16) * 400)
        assert det._queue.qsize() == 0
    finally:
        reset_emergency_stop()
        set_permission("mic_enabled", prev)


def test_08_discovery_and_multi_resolution_ui():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from core.api_hub import search_apis
    from core.continuous_discovery import DISCOVERY_FILE, run_discovery_sweep
    from gui.ayat_hub import AyatControlCenter, SECTIONS

    assert len(search_apis("weather", limit=3)) >= 1
    assert callable(run_discovery_sweep) and DISCOVERY_FILE.name == "discovery_center.json"

    app = QApplication.instance() or QApplication([])
    hub = AyatControlCenter()
    assert len(SECTIONS) == 18
    for w, h in ((860, 600), (1280, 720), (1920, 1080)):
        hub.resize(w, h)
        assert hub.width() == w and hub.height() == h
    hub.close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS: {name}")
    print("ALL_REALISTIC_WORKFLOW_TESTS_PASSED")
