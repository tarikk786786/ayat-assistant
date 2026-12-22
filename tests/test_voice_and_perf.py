"""
Voice pronunciation, EchoGuard latency, barge-in stop timing, and MultiBrain
HTTP keep-alive pool tests.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_hinglish_urdu_pronunciation_normalization():
    from core.tts import normalize_hinglish_urdu, pick_indian_female_edge_voice

    s = normalize_hinglish_urdu("Assalamu Alaikum Tarik! Balasore aur Odisha ka mausam InshaAllah achha rahega۔")
    assert "baalaasore" in s.lower()
    assert "odeesha" in s.lower()
    assert "taariq" in s.lower()
    assert "insha allah" in s.lower()
    assert "۔" not in s

    assert pick_indian_female_edge_voice("नमस्ते") == "hi-IN-SwaraNeural"
    assert pick_indian_female_edge_voice("السلام علیکم") == "ur-IN-GulNeural"
    assert pick_indian_female_edge_voice("Assalamu Alaikum") == "en-IN-NeerjaNeural"


def test_echo_guard_and_barge_in_stop_latency():
    from core.echo import EchoGuard
    from core.tts import KokoroTTSEngine

    g = EchoGuard()
    rng = np.random.default_rng(42)
    blk = (rng.normal(0, 0.2, 1024)).astype(np.float32)
    g.note_output(blk, 24000, level=0.3)

    t0 = time.perf_counter()
    results = [g.is_user_speech(blk, 16000, level=0.25) for _ in range(50)]
    per_block_ms = (time.perf_counter() - t0) * 1000 / 50
    assert per_block_ms < 10.0
    assert results[-1] is False  # pure echo must NOT self-trigger barge-in

    t1 = time.perf_counter()
    KokoroTTSEngine.stop()
    stop_ms = (time.perf_counter() - t1) * 1000
    assert stop_ms < 150.0
    print(f"ECHO_PER_BLOCK_MS={per_block_ms:.3f} BARGE_IN_STOP_MS={stop_ms:.3f}")


def test_multibrain_shared_http_client_reused():
    from core import multi_brain as mb

    c1 = mb._get_shared_http_client()
    c2 = mb._get_shared_http_client()
    assert c1 is c2
    assert not c1.is_closed
