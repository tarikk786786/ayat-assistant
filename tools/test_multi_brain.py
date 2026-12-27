"""
tools/test_multi_brain.py — Verification suite for AYAT Multi-Provider AI Brain,
env-var key rotation, shared memory injection, Sarvam/GitHub/Vercel graceful
handling, and live Gemini fallback/caching.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_registry_rotation_and_missing_providers():
    from core.dev_integrations import github_user_repos, vercel_list_projects
    from core.multi_brain import (
        PROVIDERS, _next_key, _shared_system_prompt, get_brain_dashboard,
        sarvam_tts, select_provider_chain,
    )

    expected = {"gemini", "ollama", "groq", "openrouter", "deepseek", "nvidia", "huggingface", "aimlapi", "sarvam"}
    assert expected.issubset(set(PROVIDERS.keys()))

    # Multi-key rotation
    os.environ["GROQ_API_KEYS"] = "gsk_test_key_one_1234, gsk_test_key_two_5678"
    k1 = _next_key("groq")
    k2 = _next_key("groq")
    assert k1 != k2 and k1 in ("gsk_test_key_one_1234", "gsk_test_key_two_5678")
    os.environ.pop("GROQ_API_KEYS", None)

    # Unconfigured providers gracefully report missing env keys (skip if .env loaded)
    os.environ.pop("SARVAM_API_KEY", None)
    assert sarvam_tts("Namaste")["ok"] is False
    assert isinstance(vercel_list_projects().get("ok"), bool)
    assert isinstance(github_user_repos().get("ok"), bool)

    # Shared memory & AYAT identity injected
    sp = _shared_system_prompt()
    assert "AYAT" in sp and "[AYAT STYLE]" in sp

    dash = get_brain_dashboard()
    assert len(dash["providers"]) == 9
    chain = select_provider_chain("reasoning")
    assert "ollama" not in chain
    assert all(PROVIDERS[pid]["free_or_local"] for pid in chain)
    print("PASS  9-provider brain, key rotation, shared memory & missing-key safety")


def test_live_fallback_and_cache():
    from core.multi_brain import chat_with_fallback
    from plugins import ayat_suite

    res1 = chat_with_fallback("Reply with exactly one word: Salam", task_type="fast")
    if res1.get("ok"):
        res2 = chat_with_fallback("Reply with exactly one word: Salam", task_type="fast")
        assert res2["ok"] is True and res2["cached"] is True
        print(f"PASS  Live multi-brain ({res1['provider']}, {res1['latency_ms']} ms) + cache hit")
    else:
        print(f"INFO  Live provider skipped (offline/no quota): {res1}")

    bs = json.loads(ayat_suite.run({"action": "brain_status"}))
    assert len(bs["providers"]) == 9
    print("PASS  ayat_suite brain_status")


if __name__ == "__main__":
    test_registry_rotation_and_missing_providers()
    test_live_fallback_and_cache()
    print("ALL_MULTI_BRAIN_TESTS_PASSED")
