"""Optional offline reference for the public Groq/Sarvam comparison."""
import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evaluation.multilingual.compare import HERE, measure, samples, summarize
from evaluation.voice_benchmark import read_pcm
from providers.stt_whisper import WhisperSTT


async def run(model, dest):
    if not (model / "model.bin").is_file():
        raise ValueError("Expected a local faster-whisper model folder.")
    stt = WhisperSTT({"model": str(model.resolve()), "device": "cpu"})
    await stt._ensure_model()
    rows = []
    pairs = samples()
    dest.parent.mkdir(parents=True, exist_ok=True)
    for row, _ in pairs:
        audio = read_pcm(HERE / "samples" / (row["id"] + ".wav"))
        start = time.perf_counter()
        transcript = await stt.transcribe(audio, 16000)
        rows.append(measure(row, transcript, round(1000 * (time.perf_counter() - start))))
        report = {
            "model": model.name,
            "complete": len(rows) == len(pairs),
            "summary": summarize(rows),
            "cases": rows,
        }
        dest.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(row["id"], rows[-1]["ms"], "ms", flush=True)


if __name__ == "__main__":
    asyncio.run(run(Path(sys.argv[1]), HERE / "results" / "local.json"))
