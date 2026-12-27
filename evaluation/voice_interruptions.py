"""Optional controller-level human stop/echo tests. No live microphone."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluation.voice_benchmark import DATA, read_pcm

VALIDATION = {"229978fd", "26e573a9", "3f170018", "5184ed3e", "aef8dcf5", "bf8d5617", "d9b50b8b", "ffd2ba2f"}


async def run():
    from tools.voice_interrupt_replay import overlap, recovery

    ref = np.frombuffer(read_pcm(DATA / "voice_reference.wav", 24000), "<i2")
    clips = {f.stem: read_pcm(f) for f in sorted((DATA / "voice_stop").glob("*.wav"))}
    if len(clips) != 16:
        raise ValueError("Expected sixteen pinned Speech Commands clips")
    events = []
    for label, echo, rms in [
        ("clean", False, 0),
        ("echo", True, 0),
        ("noise", False, 100),
        ("both", True, 100),
    ]:
        for start in (0, 20):
            for name, pcm in [*clips.items(), ("silence", bytes(32000))]:
                result = await overlap(name, start, echo, clip=pcm, noise_rms=rms, playback=ref)
                result["condition"] = label
                if name != "silence":
                    result["split"] = "validation" if name.split("_")[0] in VALIDATION else "development"
                events.append(result)
    control = await recovery(False)
    recovered = await recovery(True)
    positive = [r for r in events if r["prompt"] != "silence"]
    hits = [
        r for r in positive if r["queue_drained"] and r["trigger_ms"] is not None and r["trigger_ms"] >= 0
    ]
    false_stops = sum(
        r["trigger_ms"] is not None and (r["prompt"] == "silence" or r["trigger_ms"] < 0) for r in events
    )
    stats = {
        "clips": len(clips),
        "voice_trials": len(positive),
        "detected": len(hits),
        "controls": len(events) - len(positive),
        "false_stops": false_stops,
        "reply_control": control,
        "recovered": recovered,
    }
    stats["validation_detected"] = sum(r["split"] == "validation" for r in hits)
    stats["median_trigger_ms"] = float(np.median([r["trigger_ms"] for r in hits])) if hits else None
    return {"summary": stats, "trials": events}


if __name__ == "__main__":
    results = asyncio.run(run())
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "evaluation/results/interruptions.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(results, indent=2), encoding="utf-8")
    stats = results["summary"]
    print(stats)
    sys.exit(
        int(
            stats["detected"] < 54
            or stats["validation_detected"] < 31
            or not stats["reply_control"]
            or not stats["recovered"]
            or bool(stats["false_stops"])
        )
    )
