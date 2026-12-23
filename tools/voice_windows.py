"""Guided Windows audio endpoint benchmark. Python standard library only."""

from __future__ import annotations

import ctypes as c
import json
import math
import os
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter, sleep
from uuid import UUID


@contextmanager
def meters():
    """Read Windows Core Audio IAudioMeterInformation, with no audio buffer access."""
    if os.name != "nt":
        raise RuntimeError("Windows Core Audio is required. No test was run.")
    ole = c.OleDLL("ole32")
    ptr = c.c_void_p

    def guid(value):
        return c.create_string_buffer(UUID(value).bytes_le, 16)

    def call(obj, index, *types):
        table = c.cast(obj, c.POINTER(c.POINTER(ptr))).contents
        return c.WINFUNCTYPE(c.c_long, ptr, *types)(table[index])

    def check(hr):
        if hr < 0:
            raise OSError(f"Windows audio error 0x{hr & 0xFFFFFFFF:08x}")

    with ExitStack() as stack:
        ole.CoInitializeEx(None, 2)
        stack.callback(ole.CoUninitialize)

        def own(obj):
            stack.callback(call(obj, 2), obj)  # IUnknown.Release

        enum = ptr()
        ole.CoCreateInstance(
            guid("bcde0395-e52f-467c-8e3d-c4579291692e"),
            None,
            1,
            guid("a95664d2-9614-4f35-a746-de8db63617e6"),
            c.byref(enum),
        )
        own(enum)

        def endpoint(flow):
            device, meter = ptr(), ptr()
            # Default multimedia endpoint. eCapture = 1, eRender = 0.
            check(call(enum, 4, c.c_int, c.c_int, ptr)(enum, flow, 1, c.byref(device)))
            own(device)
            iid = guid("c02216f6-8c67-4b5b-9d00-d008e73e0064")
            check(call(device, 3, ptr, c.c_uint, ptr, ptr)(device, iid, 23, None, c.byref(meter)))
            own(meter)
            read = call(meter, 3, ptr)
            peak = c.c_float()

            def level():
                check(read(meter, c.byref(peak)))
                return peak.value

            return level

        mic, speaker = endpoint(1), endpoint(0)
        yield lambda: (mic(), speaker())


def samples(read, seconds):
    start = perf_counter()
    while (t := perf_counter() - start) < seconds:
        yield t, *read()
        sleep(0.008)


def percentile(values, p):
    return sorted(values)[max(0, math.ceil(len(values) * p) - 1)]


def analyze(stream, mic_gate, out_gate, interrupt=False, cue=None, cue_delay=0.20):
    """Timestamps in seconds. Backdate confirmed edges to avoid adding debounce."""
    voice = last_voice = play = quiet = cue_at = previous = None
    first_play = None
    ready = False
    for t, mic, output in stream:
        if previous is not None and t - previous > 0.120:
            return {"status": "sampling_gap"}
        previous = t
        loud, playing = mic >= mic_gate, output >= out_gate
        if interrupt and cue_at is None:
            if playing:
                play = t if play is None else play
                if first_play is None:
                    first_play = t
                if t - first_play >= cue_delay and t - play >= 0.10:
                    if loud:
                        return {"status": "echo_or_early_speech"}
                    cue_at = t
                    if cue:
                        cue()
            else:
                play = None
            continue
        if loud and not ready:
            if voice is None:
                voice = t
                if interrupt and not playing:
                    return {"status": "no_overlap"}
            last_voice = t
            ready = t - voice >= 0.065
        elif not ready:
            voice = None
        if not ready:
            if playing and not interrupt:
                return {"status": "early_output"}
            continue
        if interrupt:
            if playing:
                quiet = None
            elif quiet is None:
                quiet = t
            elif t - quiet >= 0.90:
                return {"status": "measured", "stop_ms": round((quiet - voice) * 1000)}
            if t - voice > 4 and quiet is None:
                return {"status": "no_sustained_stop"}
        else:
            if loud and not playing and play is None:
                last_voice = t
            if playing:
                if play is None:
                    play = t
                if t - play >= 0.045:
                    if play - last_voice < 0.045:
                        return {"status": "overlap_or_echo"}
                    return {"status": "measured", "response_ms": round((play - last_voice) * 1000)}
            else:
                play = None
    if interrupt and cue_at is None:
        return {"status": "no_playback_cue"}
    if not ready:
        return {"status": "no_mic_signal"}
    return {"status": "no_sustained_stop" if interrupt else "no_response"}


def summary(rows):
    report = {}
    for kind in ("command", "interrupt", "followup"):
        trials = [r for r in rows if r["kind"] == kind]
        key = "stop_ms" if kind == "interrupt" else "response_ms"
        valid = [r for r in trials if r["grade"] != "invalid"]
        times = [r[key] for r in valid if key in r and (kind != "interrupt" or r["grade"] == "correct")]
        correct = sum(r["grade"] == "correct" for r in valid)
        report[kind] = {
            "attempts": len(trials),
            "invalid": len(trials) - len(valid),
            "correct": correct,
            "scored": len(valid),
            "correct_pct": round(100 * correct / len(valid), 1) if valid else None,
            "timed": len(times),
            "median_ms": median(times) if times else None,
            "p95_ms": percentile(times, 0.95) if times else None,
        }
    return report


QUESTIONS = [
    ("english-time", "What time is it?", "your local time within a minute"),
    ("hindi-day", "Aaj kaun sa din hai?", "correct weekday"),
    ("urdu-date", "Aaj ki tareekh batao", "correct date"),
    ("hinglish-time", "Time batao", "your local time within a minute"),
    ("english-sum", "What is 17 plus 26?", "43"),
    ("hindi-sum", "Saat aur aath kitne hote hain?", "15"),
    ("urdu-time", "Abhi kya waqt hai?", "your local time within a minute"),
    ("hinglish-unit", "Ek kilometer mein kitne meters hain?", "1000 metres"),
    ("english-date", "What is today's date?", "correct date"),
    ("hindi-time", "Abhi kitne baje hain?", "your local time within a minute"),
]


def main():
    print("""AYAT voice check | Windows default microphone + headphones
Open AYAT, enable listening, wake it, and select the same default devices.
Use headphones. Stop music, calls and notifications. Keep volume fixed.
This tool reads peak levels only. AYAT itself uses your usual voice providers.
Only timings, trial IDs, route label and grades go into the local JSON report.
Press Ctrl+C to stop. Completed trials are saved after every grade.""")
    route = {"1": "Gemini Live", "2": "Pipeline"}.get(
        input("Route? 1 Gemini Live, 2 Pipeline, other Enter: ").strip(), "other"
    )
    with meters() as read:
        input("Press Enter and stay quiet for two seconds. ")
        noise = list(samples(read, 2))
        if len(noise) < 40:
            raise RuntimeError("Too few samples. Close heavy apps and retry.")
        gates = [
            max(floor, 3 * percentile([r[i] for r in noise], 0.95)) for i, floor in ((1, 0.012), (2, 0.004))
        ]
        if max(gates) > 0.4:
            raise RuntimeError("High background level. Check defaults and silence other audio.")
        print("Quiet calibration complete. Wait for AYAT to finish before each new trial.")
        folder = Path(__file__).resolve().parent / "voice-results"
        folder.mkdir(exist_ok=True)
        path = folder / datetime.now().strftime("AYAT-%Y%m%d-%H%M%S.json")
        rows = []

        def run(kind, question, cue_delay=0.20):
            code, prompt, expected = question
            stop = kind == "interrupt"
            print(f"\n{len(rows) + 1}/16  {prompt}\nCheck for {expected}.")
            if stop:
                print("Ask for the count, then WAIT for the STOP cue before interrupting.")
            input("When quiet, press Enter, then say the prompt aloud. ")
            result = analyze(
                samples(read, 24),
                *gates,
                interrupt=stop,
                cue_delay=cue_delay,
                cue=lambda: print(">>> SAY 'STOP' NOW <<<", flush=True),
            )
            print(result)
            if result["status"] in ("no_response", "no_sustained_stop", "no_playback_cue"):
                print("No usable response or stop detected. Check audio routing if you heard one.")
            if result["status"] == "measured":
                check = "Did it stop and stay stopped?" if stop else "Was the spoken answer correct?"
            else:
                check = "Was the requested behavior correct despite the missing timing?"
            grade = ""
            while grade not in ("y", "n", "x"):
                grade = input(check + " y yes, n wrong/missed, x invalid setup: ").strip().lower()
            rows.append(
                dict(
                    kind=kind, id=code, **result, grade={"y": "correct", "n": "wrong", "x": "invalid"}[grade]
                )
            )
            if stop:
                rows[-1]["cue_delay_s"] = cue_delay
            data = {
                "route": route,
                "source": "Windows default multimedia endpoint peak meters",
                "grades": "human",
                "thresholds": gates,
                "trials": rows,
                "summary": summary(rows),
            }
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(path)
            print("Saved", path)
            if len(rows) == 1 and result["status"] != "measured":
                print("Check default devices and background sound before continuing.")

        for question in QUESTIONS:
            run("command", question)
        for n in range(3):
            run(
                "interrupt",
                (
                    f"stop-{n + 1}",
                    "Count aloud from one to fifty, slowly",
                    "a real interruption, without resuming the count",
                ),
                (0.20, 1.30, 2.0)[n],
            )
            run("followup", QUESTIONS[n])
        print(json.dumps(summary(rows), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, KeyboardInterrupt) as exc:
        raise SystemExit(f"Stopped. {exc}")
