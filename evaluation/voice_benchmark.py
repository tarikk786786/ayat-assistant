"""Offline, side-effect-free evaluation of AYAT's exact command path."""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import statistics
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evaluation" / "datasets"
sys.path.insert(0, str(ROOT))

from core.quick_commands import parse

LANGUAGES = {"en": "en-us", "hi": "hi", "ur": "ur", "mix": "hi"}
SAMPLE = {"time1", "date1", "calc1", "vol40", "neg2"}


def commands():
    seen = set()
    with (DATA / "voice_commands.tsv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            for lang in LANGUAGES:
                key = f"{row['id']}-{lang}"
                if key in seen or not row[lang].strip() or not row["expected"]:
                    raise ValueError(f"Invalid benchmark case {key}")
                seen.add(key)
                yield key, lang, row[lang], row["expected"]


def route(text):
    cmd = parse(text)
    return cmd.kind + (":" + cmd.value if cmd.value else "") if cmd else "none"


def score(key, lang, text, expected):
    actual = route(text)
    return {
        "id": key,
        "language": lang,
        "expected": expected,
        "actual": actual,
        "match": actual == expected,
        "wrong_action": actual != expected and actual.startswith(("volume:", "open_app:")),
    }


def summary(rows):
    positive = [r for r in rows if r["expected"] != "none"]
    negative = [r for r in rows if r["expected"] == "none"]
    result = {
        "requests": len(positive),
        "correct": sum(r["match"] for r in positive),
        "negative": len(negative),
        "unexpected_shortcuts": sum(not r["match"] for r in negative),
        "wrong_actions": sum(r["wrong_action"] for r in rows),
    }
    if rows and "recognition_ms" in rows[0]:
        result.update(
            median_ms=round(statistics.median(r["recognition_ms"] for r in rows), 1),
            empty=sum(r["empty"] for r in rows),
        )
    return result


def read_pcm(path, rate=16000):
    with wave.open(str(path), "rb") as f:
        if (f.getnchannels(), f.getframerate(), f.getsampwidth(), f.getcomptype()) != (1, rate, 2, "NONE"):
            raise ValueError(f"{path.name} requires {rate} Hz mono 16-bit PCM")
        if not 0 < f.getnframes() <= rate * 20:
            raise ValueError("Clips must be between 0 and 20 seconds")
        pcm = f.readframes(f.getnframes())
        if len(pcm) != 2 * f.getnframes():
            raise ValueError("Truncated WAV")
        return pcm


def noisy(pcm, seed, snr=12):
    """Reproducible additive broadband noise, scaled by clip RMS."""
    import numpy as np

    signal = np.frombuffer(pcm, "<i2").astype(float)
    noise = np.random.default_rng(seed).standard_normal(len(signal))
    gain = np.sqrt(np.mean(signal**2)) * 10 ** (-snr / 20)
    return np.clip(signal + gain * noise, -32768, 32767).astype("<i2").tobytes()


async def audio_cases(args):
    from providers.stt_whisper import WhisperSTT

    if not (args.model / "model.bin").is_file():
        raise ValueError("Pass a local faster-whisper model directory")
    recognizer = WhisperSTT({"model": str(args.model.resolve()), "device": "cpu"})
    await recognizer._ensure_model()
    source = "recorded" if args.recordings else "synthetic"
    if args.recordings and not args.recordings.is_dir():
        raise ValueError("Recording folder not found")
    groups = {source + "-clean": [], source + "-noise12": []}
    for key, lang, prompt, expected in commands():
        if args.recordings:
            path = args.recordings / (key + ".wav")
            if not path.exists():
                continue
            pcm = read_pcm(path)
        else:
            if not args.all_audio and key.split("-")[0] not in SAMPLE:
                continue
            from tools.voice_replay import speech

            pcm = speech(LANGUAGES[lang], prompt)
        seed = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
        for name, clip in zip(groups, (pcm, noisy(pcm, seed))):
            start = time.perf_counter()
            heard = await recognizer.transcribe(clip, 16000)
            elapsed = 1000 * (time.perf_counter() - start)
            item = score(key, lang, heard, expected)
            item.update(empty=not bool(heard.strip()), recognition_ms=round(elapsed, 1))
            item["audio_sha256"] = hashlib.sha256(clip).hexdigest()
            if not args.recordings:
                item.update(transcript=heard)
            groups[name].append(item)
        print("Processed", key, flush=True)
    if not any(groups.values()):
        raise ValueError("No matching WAV file IDs")
    return groups


def regressions(current, reference, max_slowdown_pct=None):
    """Compare only matching cases. Never hide a drop behind an aggregate gain."""
    if current["suite_sha256"] != reference["suite_sha256"]:
        raise ValueError("Different command suite versions")
    losses = []
    for name, old in reference["cases"].items():
        if name not in current["cases"]:
            raise ValueError(f"Missing comparison group {name}")
        new = current["cases"][name]
        if [r["id"] for r in old] != [r["id"] for r in new]:
            raise ValueError(f"Input lists differ in {name}")
        for a, b in zip(old, new):
            if a.get("audio_sha256") != b.get("audio_sha256"):
                raise ValueError(f"Cannot compare different clips for {a['id']}")
            if a["match"] and not b["match"]:
                losses.append(f"{name}/{a['id']}")
        if max_slowdown_pct is not None and old and "recognition_ms" in old[0]:
            base = statistics.median(r["recognition_ms"] for r in old)
            trial = statistics.median(r["recognition_ms"] for r in new)
            if trial > base * (1 + max_slowdown_pct / 100):
                losses.append(f"{name}/recognition_ms")
    return losses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Optional local faster-whisper directory")
    parser.add_argument("--recordings", type=Path, help="Private WAV folder using case IDs")
    parser.add_argument("--all-audio", action="store_true", help="Synthesize every case")
    parser.add_argument("--out", type=Path, default=ROOT / "evaluation/results/voice.json")
    parser.add_argument("--compare", type=Path, help="Fail on previously correct cases lost since a run")
    parser.add_argument(
        "--max-slowdown-pct", type=float, help="Allowed median recognition slowdown when comparing audio runs"
    )
    args = parser.parse_args()
    if args.max_slowdown_pct is not None and (
        not args.model or not args.compare or not args.max_slowdown_pct >= 0
    ):
        parser.error("Specify --model, --compare and a nonnegative slowdown percentage")
    if args.recordings and args.all_audio:
        parser.error("Choose either recorded clips or synthesized audio")
    if (args.recordings or args.all_audio) and not args.model:
        parser.error("Audio tests require --model")
    groups = {"text": [score(*case) for case in commands()]}
    if args.model:
        groups.update(asyncio.run(audio_cases(args)))
    stats = {k: summary(v) for k, v in groups.items()}
    result = {
        "suite_sha256": hashlib.sha256((DATA / "voice_commands.tsv").read_bytes()).hexdigest(),
        "model": args.model.name if args.model else None,
        "summary": stats,
        "cases": groups,
    }
    if args.compare:
        if args.compare.resolve() == args.out.resolve():
            parser.error("Write the new result to a different file")
        result["regressions"] = regressions(
            result, json.loads(args.compare.read_text(encoding="utf-8")), args.max_slowdown_pct
        )
        print("Lost cases", result["regressions"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2))
    return int(
        bool(result.get("regressions"))
        or any(not r["match"] for r in groups["text"])
        or any(v["wrong_actions"] or v["unexpected_shortcuts"] for v in stats.values())
    )


if __name__ == "__main__":
    sys.exit(main())
