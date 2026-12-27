"""Fast command and human interruption checks for the existing offline CI job."""

import numpy as np
import pytest

from core.echo import EchoGuard
from evaluation.voice_benchmark import (
    DATA,
    commands,
    noisy,
    read_pcm,
    regressions,
    route,
    score,
    summary,
)


def test_balanced_command_suite():
    suite = list(commands())
    assert len(suite) == len({key for key, *_ in suite}) == 240
    for language in ("hi", "ur", "mix", "en"):
        rows = [score(*c) for c in suite if c[1] == language]
        assert len(rows) == 60
        assert summary(rows) == {
            "requests": 40,
            "correct": 40,
            "negative": 20,
            "unexpected_shortcuts": 0,
            "wrong_actions": 0,
        }


@pytest.mark.parametrize("case", list(commands()), ids=lambda c: c[0])
def test_exact_shortcut(case):
    assert route(case[2]) == case[3]


@pytest.mark.parametrize(
    "message",
    [
        "awaaz do",
        "आवाज़ दो",
        "آواز دو",
        "volume one",
        "set volume to four or five",
        "volume thirty five percent tomorrow",
        "volume दो नहीं",
        "आवाज़ चालीस मत करो",
        "volume twenty- one",
        "volume 4five",
        "volume do not change",
        "volume minus one",
        "set volume to one hundred and five",
        "volume bees se tees kar do",
        "set volume to sixty five-ish",
        "Don't set volume to eighty",
        "increase volume by fifty percent",
        "volume twenty one point five",
    ],
)
def test_ambiguous_number_words_do_not_execute(message):
    assert route(message) == "none"


@pytest.mark.parametrize(
    ("message", "level"),
    [
        ("वॉल्यूम दो कर दो", 2),
        ("set volume to ninety-nine", 99),
        ("volume seventy-three percent", 73),
        ("Awaaz chaalis kar do", 40),
        ("والیوم انتیس کر دو", 29),
        ("आवाज़ इक्यावन कर दो", 51),
        ("set the volume to twelve", 12),
        ("volume two percent", 2),
        ("volume zero percent", 0),
    ],
)
def test_more_spoken_numbers(message, level):
    assert route(message) == f"volume:{level}"


def test_comparison_exposes_individual_losses():
    def result(a, b):
        return {"suite_sha256": "abc", "cases": {"text": [{"id": "a", "match": a}, {"id": "b", "match": b}]}}

    assert regressions(result(True, False), result(False, True)) == ["text/b"]
    with pytest.raises(ValueError):
        regressions(result(True, False), dict(result(True, False), suite_sha256="other"))


def test_noise_and_pinned_recordings():
    clips = sorted((DATA / "voice_stop").glob("*.wav"))
    assert len(clips) == len({p.name.split("_")[0] for p in clips}) == 16
    for clip in clips:
        pcm = read_pcm(clip)
        assert 16000 <= len(pcm) <= 32000
        assert noisy(pcm, 12) == noisy(pcm, 12) != pcm
        assert noisy(pcm, 12) != noisy(pcm, 13)


def level(block):
    rms = float(np.sqrt(np.mean(block.astype(float) ** 2)))
    return min(1.0, max(0.0, (rms - 60) / 2540))


def test_first_second_human_stops_and_echo_controls():
    # Lightweight spectral regression. Run evaluation/voice_interruptions.py
    # separately to exercise the actual callback and playback queue.
    ref = np.frombuffer(read_pcm(DATA / "voice_reference.wav", 24000), "<i2")
    speakers = sorted((DATA / "voice_stop").glob("*.wav"))

    def detected(pcm):
        guard = EchoGuard()
        count = 0
        for i in range(len(pcm) // 1024):
            output = ref[1536 * i : 1536 * (i + 1)]
            mic = pcm[1024 * i : 1024 * (i + 1)]
            guard.note_output(output, 24000, level(output), when=i * 0.064)
            found = guard.is_user_speech(mic[:, None], 16000, level(mic), when=i * 0.064)
            count = count + 1 if found else 0
            if count >= 3:
                return True
        return False

    hits = sum(detected(np.frombuffer(read_pcm(path), "<i2")) for path in speakers)
    assert hits >= 6, hits
    clean = np.interp(np.arange(16000) * 1.5, np.arange(len(ref)), ref)
    for shift in [0, 240, 832, 1600]:
        for gain in [0.1, 0.3, 0.6, 1.0]:
            signal = np.r_[np.zeros(shift), clean] * gain
            for echo in (
                signal,
                signal + 0.55 * np.roll(signal, 373),
                np.convolve(signal, np.ones(6) / 6, mode="same"),
                signal + np.random.default_rng(123).normal(0, 175, len(signal)),
            ):
                assert not detected(np.clip(echo, -32768, 32767).astype("<i2"))


def test_reject_different_audio_and_detect_slowdown():
    def run(ms, clip):
        return {
            "suite_sha256": "suite",
            "cases": {
                "recorded": [{"id": "vol40-en", "match": True, "audio_sha256": clip, "recognition_ms": ms}]
            },
        }

    assert not regressions(run(100, "same"), run(100, "same"), 10)
    assert regressions(run(120, "same"), run(100, "same"), 10) == ["recorded/recognition_ms"]
    with pytest.raises(ValueError, match="different clips"):
        regressions(run(100, "different"), run(100, "same"), 10)
