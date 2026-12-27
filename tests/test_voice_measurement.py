import asyncio

import numpy as np
import pytest

from core.echo import band_energies
from providers.engine_pipeline import PipelineEngine
from tools.voice_windows import analyze, summary


def trace(mic=(), output=(), seconds=6):
    for i in range(seconds * 100):
        t = i / 100
        yield t, float(any(a <= t < b for a, b in mic)), float(any(a <= t < b for a, b in output))


def test_sounddevice_mono_matches_flat_and_has_energy():
    samples = (2000 * np.sin(2 * np.pi * 440 * np.arange(1024) / 16000)).astype("int16")
    mono = band_energies(samples[:, None], 16000)
    assert mono.shape == (68,) and np.max(mono) > 0
    assert np.argmax(mono) == 2  # 440 Hz belongs in the 400–500 Hz band
    np.testing.assert_allclose(mono, band_energies(samples, 16000))


@pytest.mark.parametrize("worker", [False, True])
def test_cancel_marker_precedes_next_reply(worker):
    async def check():
        engine = PipelineEngine(None)
        pending = engine._gen = asyncio.create_task(asyncio.sleep(10))
        if worker:
            await asyncio.to_thread(engine.interrupt)
        else:
            engine.interrupt()
        await asyncio.gather(pending, return_exceptions=True)
        assert pending.cancelled()
        assert engine._gen is None
        marker = engine._queue.get_nowait()
        assert marker.server_content.turn_complete
        await engine.close()

    asyncio.run(check())


def test_response_measures_last_word_to_first_output():
    samples = trace(((0.2, 0.45), (0.7, 1)), ((1.25, 1.26), (1.6, 2)))
    result = analyze(samples, 0.1, 0.1)
    assert result == {"status": "measured", "response_ms": 610}


@pytest.mark.parametrize(
    "mic,output,status",
    [
        ((), (), "no_mic_signal"),
        (((0.1, 0.2),), (), "no_response"),
        ((), ((0.3, 0.8),), "early_output"),
        (((0.1, 0.5),), ((0.4, 0.6),), "overlap_or_echo"),
    ],
)
def test_invalid_attempts_must_not_create_fast_results(mic, output, status):
    assert analyze(trace(mic, output), 0.1, 0.1) == {"status": status}


def test_stop_waits_for_sustained_silence_but_times_first_quiet_sample():
    samples = trace(((1, 1.4),), ((0.1, 1.1), (1.28, 1.5)))
    assert analyze(samples, 0.1, 0.1, True) == {"status": "measured", "stop_ms": 500}


def test_no_stop_or_no_overlap_has_no_latency():
    assert analyze(trace(((1, 1.2),), ((0.1, 6),)), 0.1, 0.1, True)["status"] == "no_sustained_stop"
    assert analyze(trace(((1, 1.2),), ((0.1, 0.7),)), 0.1, 0.1, True)["status"] == "no_overlap"
    assert analyze(iter([(0, 0, 0), (1, 0, 0)]), 0.1, 0.1)["status"] == "sampling_gap"


def test_failed_stops_count_but_are_never_timed_as_success():
    rows = [
        {"kind": "interrupt", "grade": "correct", "stop_ms": 420},
        {"kind": "interrupt", "grade": "invalid", "stop_ms": 200},
        {"kind": "interrupt", "grade": "wrong", "stop_ms": 160},
        {"kind": "command", "grade": "wrong"},
    ]
    scores = summary(rows)
    assert scores["interrupt"]["correct_pct"] == 50
    assert scores["interrupt"]["median_ms"] == 420
    assert scores["command"]["correct_pct"] == 0
    assert scores["command"]["median_ms"] is None
    assert scores["followup"]["correct_pct"] is None


def test_delayed_stop_cue_survives_short_pauses():
    samples = trace(((2.2, 2.5),), ((0.1, 0.6), (0.7, 1.4), (1.55, 2.6)))
    cue = []
    result = analyze(samples, 0.1, 0.1, True, lambda: cue.append(True), cue_delay=2)
    assert result == {"status": "measured", "stop_ms": 400}
    assert cue == [True]


def test_guided_check_saves_all_grades_and_no_raw_samples(tmp_path, monkeypatch):
    import contextlib
    import json
    from tools import voice_windows as w

    def streams():
        yield trace(seconds=2)
        for _ in range(10):
            yield trace(((0.1, 0.5),), ((1, 2),))
        for _ in range(3):
            yield trace(((2.5, 2.8),), ((0.1, 2.9),))
            yield trace(((0.1, 0.5),), ((1, 2),))

    seq = streams()
    answers = iter(["2", ""] + ["", "y"] * 16)
    monkeypatch.setattr(w, "__file__", str(tmp_path / "voice_windows.py"))
    monkeypatch.setattr(w, "meters", lambda: contextlib.nullcontext(None))
    monkeypatch.setattr(w, "samples", lambda *args: next(seq))
    monkeypatch.setattr("builtins.input", lambda *args: next(answers))
    w.main()
    (path,) = (tmp_path / "voice-results").glob("*.json")
    data = json.loads(path.read_text())
    assert len(data["trials"]) == 16
    assert [data["summary"][k]["timed"] for k in ("command", "interrupt", "followup")] == [10, 3, 3]
    assert data["summary"]["interrupt"]["median_ms"] == 400
    assert all(
        set(r) <= {"kind", "id", "status", "cue_delay_s", "response_ms", "stop_ms", "grade"}
        for r in data["trials"]
    )
