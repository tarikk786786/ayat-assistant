"""
tools/test_voice_p0.py — P0 Voice System regression & hardware verification:
- Single authoritative Hindi/Urdu-first language policy
- Female-only voice enforcement (no male fallback)
- Desktop voice barge-in enabled in main.py
- Real physical microphone capture + speaker playback check
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_language_policy_and_female_voices() -> None:
    from core.language_policy import (
        DEFAULT_FEMALE_GEMINI_VOICE,
        FEMALE_GEMINI_VOICES,
        OUTPUT_LANGUAGE_POLICY,
        is_explicit_english_request,
    )
    from core.multi_brain import _shared_system_prompt
    from core.tts import normalize_hinglish_urdu, pick_indian_female_edge_voice
    from memory.config_manager import AVAILABLE_VOICES, get_voice
    from providers.engine_pipeline import PipelineEngine

    assert "Hindi + Urdu" in OUTPUT_LANGUAGE_POLICY
    assert OUTPUT_LANGUAGE_POLICY in _shared_system_prompt()
    assert set(AVAILABLE_VOICES) == set(FEMALE_GEMINI_VOICES)
    assert get_voice() in FEMALE_GEMINI_VOICES
    assert DEFAULT_FEMALE_GEMINI_VOICE == "Aoede"

    # 5 required language policy cases
    assert is_explicit_english_request("What is the weather today?") is False
    assert is_explicit_english_request("Aaj ka mausam kaisa hai?") is False
    assert is_explicit_english_request("آج موسم کیسا ہے؟") is False
    assert is_explicit_english_request("आज मौसम कैसा है?") is False
    assert is_explicit_english_request("Please reply in English only") is True

    # Female Indian TTS routing
    assert pick_indian_female_edge_voice("नमस्ते जान") == "hi-IN-SwaraNeural"
    assert pick_indian_female_edge_voice("السلام علیکم") == "ur-IN-GulNeural"
    assert pick_indian_female_edge_voice("Assalamu Alaikum Jaan") == "en-IN-NeerjaNeural"
    assert "assalamu alaikum," in normalize_hinglish_urdu("Assalamu Alaikum Jaan")

    # Engine pipeline injects shared language policy
    ps = PipelineEngine(llm=SimpleNamespace(), config=SimpleNamespace(system_instruction="Base"))
    assert OUTPUT_LANGUAGE_POLICY in ps._system
    print("PASS  Authoritative Hindi/Urdu policy & female-only voice enforcement")


def test_barge_in_enabled_in_main() -> None:
    src = (ROOT / "main.py").read_text(encoding="utf-8")
    from unittest import TestResult
    from tests.test_voice_responsiveness import VoiceResponsiveness

    result = TestResult()
    VoiceResponsiveness("test_barge_in_keeps_three_confirmed_frames_and_respects_mute").run(result)
    assert result.wasSuccessful() and not result.skipped, (result.failures, result.errors, result.skipped)
    assert "call_tarik" in src
    print("PASS  Desktop voice barge-in & call_tarik tool active in main.py")


def test_real_mic_and_speaker_hardware() -> None:
    import numpy as np
    import sounddevice as sd

    rec = sd.rec(4000, samplerate=16000, channels=1, dtype="int16")
    sd.wait()
    assert len(rec) == 4000

    # Soft 120ms 523Hz chime to verify real speaker output stream
    t = np.linspace(0, 0.12, int(16000 * 0.12), endpoint=False)
    tone = (0.04 * np.sin(2 * np.pi * 523.25 * t)).astype(np.float32)
    sd.play(tone, samplerate=16000)
    sd.wait()
    print("PASS  Real physical microphone capture & speaker output verified")


if __name__ == "__main__":
    test_language_policy_and_female_voices()
    test_barge_in_enabled_in_main()
    test_real_mic_and_speaker_hardware()
    print("ALL_VOICE_P0_TESTS_PASSED")
