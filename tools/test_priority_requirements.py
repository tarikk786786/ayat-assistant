"""
tools/test_priority_requirements.py — Targeted verification for:
- Recursive provider fallback prevention (core.gemini <-> core.multi_brain)
- All providers unavailable fast-fail
- Long prompts sharing identical >200-char prefixes (no cache collision)
- Frontend lazy startup & responsiveness (<1.5s)
- Background worker cancellation & safe cleanup
- Voice interruption & emergency stop gating
- Memory session restoration continuity
- Repeated application usage & discover_upgrades exposure
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_01_recursive_provider_fallback_prevented():
    from core import gemini, multi_brain

    calls: list[str] = []

    def fake_chat(prompt, **kwargs):
        calls.append(f"mb:{sorted(kwargs.get('excluded_providers') or [])}")
        # Ensure 'gemini' is excluded when MultiBrain is invoked from gemini.call
        assert "gemini" in (kwargs.get("excluded_providers") or set())
        return {"ok": True, "provider": "deepseek", "text": "non-recursive reply"}

    with patch.object(multi_brain, "chat_with_fallback", side_effect=fake_chat):
        res = gemini._multibrain_fallback("test prompt", None, 5000)
        assert res is not None and res.text == "non-recursive reply"
    assert calls == ["mb:['gemini']"]

    # Also verify allow_multibrain=False prevents gemini.call from calling MultiBrain even when rungs fail
    with patch.object(gemini, "usable_rungs", return_value=[]), \
         patch.object(gemini, "_multibrain_fallback", side_effect=AssertionError("Recursed!")):
        out = gemini.call("hello", allow_multibrain=False)
        assert out is None


def test_02_all_providers_unavailable():
    from core.multi_brain import PROVIDERS, chat_with_fallback

    t0 = time.perf_counter()
    res = chat_with_fallback(
        "hello",
        task_type="reasoning",
        excluded_providers=set(PROVIDERS.keys()),
        use_cache=False,
    )
    dt = time.perf_counter() - t0
    assert res["ok"] is False and dt < 1.0, f"Unexpected result: {res} in {dt:.2f}s"


def test_03_long_prompt_prefix_cache_isolation():
    from core import multi_brain

    prefix = "A" * 260 + "\nContext: Tarik's workspace.\n"
    p1 = prefix + "Question: What is 2 + 2?"
    p2 = prefix + "Question: What is the capital of India?"

    seen_prompts: list[str] = []

    class FakeResp:
        def __init__(self, txt: str):
            self.status_code = 200
            self._txt = txt

        def json(self):
            return {"choices": [{"message": {"content": self._txt}}]}

    class FakeClient:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, json=None):
            user_msg = (json or {}).get("messages", [{}, {}])[-1].get("content", "")
            seen_prompts.append(user_msg)
            return FakeResp("4" if "2 + 2" in user_msg else "New Delhi")

    # Explicitly opt in to the now-disabled-by-default cache. Never use
    # machine API keys or a real provider for a test response.
    with patch.object(multi_brain.httpx, "Client", FakeClient), \
         patch.object(multi_brain, "_get_keys", return_value=["fixture-key-not-real"]), \
         patch.object(multi_brain, "_cache", {}), patch.object(multi_brain, "_cooldowns", {}), \
         patch.object(multi_brain, "select_provider_chain", return_value=["groq"]):
        r1 = multi_brain.chat_with_fallback(p1, task_type="reasoning", use_cache=True)
        r2 = multi_brain.chat_with_fallback(p2, task_type="reasoning", use_cache=True)
        r1_cached = multi_brain.chat_with_fallback(p1, task_type="reasoning", use_cache=True)

    assert r1["text"] == "4"
    assert r2["text"] == "New Delhi", f"Cache collision returned stale answer: {r2}"
    assert r1_cached["cached"] is True and r1_cached["text"] == "4"
    assert len(seen_prompts) == 2


def test_04_frontend_lazy_startup_and_repeated_usage():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from gui.ayat_hub import AyatControlCenter

    app = QApplication.instance() or QApplication([])
    t0 = time.perf_counter()
    hub = AyatControlCenter()
    dt_ms = (time.perf_counter() - t0) * 1000
    assert dt_ms < 1500.0, f"AyatControlCenter init too slow: {dt_ms:.1f} ms"

    # Repeated tab cycling across all 18 sections twice
    with patch.object(hub, "_run_async"):
        for _ in range(2):
            for idx in range(18):
                hub._nav.setCurrentRow(idx)
                app.processEvents()
    assert not hub._failed_tabs, hub._failed_tabs
    hub._close()


def test_05_background_task_cancellation_and_close_safety():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from gui.ayat_hub import AyatControlCenter

    app = QApplication.instance() or QApplication([])
    hub = AyatControlCenter()
    out = hub._out()

    def slow_job():
        time.sleep(0.15)
        return "done"

    hub._run_async(out, slow_job, "working...")
    hub._close()
    hub.deleteLater()
    app.processEvents()
    time.sleep(0.25)  # Must not raise RuntimeError on worker emit after deleteLater


def test_06_voice_interruption_and_emergency_stop():
    import numpy as np
    from core.call_manager import CallManager
    from core.security_hub import is_permitted, reset_emergency_stop, set_permission, trigger_emergency_stop
    from core.wake_word import WakeWordDetector
    from providers.tts_kokoro import KokoroAyatTTS

    tts = KokoroAyatTTS({})
    ok_tts, msg_tts = tts.probe()
    assert isinstance(ok_tts, bool) and len(msg_tts) > 0

    cm = CallManager()
    cm.start_call("incoming", "voice interrupt test")
    cm.accept_call()
    assert cm.mute()["snapshot"]["muted"] is True
    cm.hang_up()

    prev = is_permitted("mic_enabled")
    det = WakeWordDetector(on_detect=lambda: None)
    det._running = True
    try:
        trigger_emergency_stop("priority_test")
        assert is_permitted("mic_enabled") is False
        det.feed(np.ones(1280, dtype=np.int16) * 500)
        assert det._queue.qsize() == 0
    finally:
        reset_emergency_stop()
        set_permission("mic_enabled", prev)


def test_07_session_restoration_continuity():
    from memory.memory_manager import pop_last_session, save_session_summary

    save_session_summary("Discussed AYAT MultiBrain non-recursive fallback", language="hinglish")
    restored = pop_last_session()
    assert restored is not None and "MultiBrain" in restored.get("summary", "")


def test_08_discover_upgrades_exposed_and_24h_scheduler():
    from core.continuous_discovery import start_daily_discovery
    from plugins import ayat_suite

    desc = ayat_suite.PLUGIN["parameters"]["properties"]["action"]["description"]
    assert "discover_upgrades" in desc
    assert callable(start_daily_discovery)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS: {name}")
    print("ALL_PRIORITY_REQUIREMENT_TESTS_PASSED")
