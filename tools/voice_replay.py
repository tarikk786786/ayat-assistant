"""Optional Linux lab replay. Uses local model paths and eSpeak NG, never executes actions."""

import asyncio
import json
import sys
from pathlib import Path
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.quick_commands import answer
from providers import audio
from providers.engine_pipeline import PipelineEngine
from providers.stt_whisper import WhisperSTT
from providers.tts_system import SystemTTS

# Keep acoustic test material fixed across runs. The target comes from the
# written command, independently of what the recognizer returns.
CASES = [
    ("en-us", "What time is it?", "time"),
    ("en-us", "What day is it today?", "day"),
    ("en-us", "What is today's date?", "date"),
    ("en-us", "Open calculator", "open_app:Calculator"),
    ("en-us", "Set volume to forty percent", "volume:40"),
    ("hi", "अभी कितने बजे हैं", "time"),
    ("hi", "आज कौन सा दिन है", "day"),
    ("hi", "आज की तारीख बताओ", "date"),
    ("hi", "कैलकुलेटर खोलो", "open_app:Calculator"),
    ("hi", "वॉल्यूम चालीस कर दो", "volume:40"),
    ("ur", "ابھی کیا وقت ہے", "time"),
    ("ur", "آج کون سا دن ہے", "day"),
    ("ur", "آج کی تاریخ بتاؤ", "date"),
    ("ur", "کروم کھولو", "open_app:Google Chrome"),
    ("ur", "والیوم پچیس کر دو", "volume:25"),
    ("en-us", "Do not open calculator", "no shortcut"),
    ("hi", "क्रोम मत खोलो", "no shortcut"),
    ("ur", "کروم مت کھولو", "no shortcut"),
]


def speech(voice, text, rate=16000):
    wav = SystemTTS({"voice": voice})._synth_blocking(text)
    return audio.wav_to_pcm(wav, rate)


class NoCloud:
    """Unmatched commands must not leave this dry run."""

    async def chat(self, *args):
        if False:
            yield {}


async def trial(stt, voice, prompt, expected):
    pcm = bytes(8192) + speech(voice, prompt) + bytes(32000)
    frames = [pcm[i : i + 2048] for i in range(0, len(pcm) - 2047, 2048)]
    last = max(i for i, f in enumerate(frames) if np.max(np.abs(audio.to_float32(f))) > 0.02)
    row = {"voice": voice, "prompt": prompt, "expected": expected, "transcript": "", "match": False}
    engine = PipelineEngine(NoCloud(), stt=stt, tts=SystemTTS({"voice": "en-us"}))
    engine.auto_turn = True
    observed = []

    def dry_run(cmd):
        observed.append(cmd.kind + (":" + cmd.value if cmd.value else ""))
        if cmd.kind in {"day", "time", "date"}:
            return answer(cmd, None, style="english_indian")
        return ""  # Never invoke an application or change a setting.

    engine.set_quick_handler(dry_run)
    original = engine._emit

    async def capture(msg):
        if msg.data and np.max(np.abs(audio.to_float32(msg.data))) > 0.02:
            row.setdefault("first_pcm_ms", round(1000 * (perf_counter() - start) + gap, 1))
        if msg.server_content and msg.server_content.input_transcription:
            row["transcript"] = msg.server_content.input_transcription.text
        await original(msg)

    engine._emit = capture
    try:
        for i, block in enumerate(frames):
            start = perf_counter()
            gap = (i - last) * 64
            await engine.send_realtime_input(audio={"data": block, "mime_type": "audio/pcm"})
            if engine._gen or engine._timing.get("stt") is not None:
                row.update(endpoint_ms=gap, recognition_ms=round((perf_counter() - start) * 1000, 1))
                if engine._gen:
                    await engine._gen
                break
        row["route"] = observed[0] if observed else "no shortcut"
        row["match"] = bool(row["transcript"]) and row["route"] == expected
        if "first_pcm_ms" in row and (not row["match"] or gap < 0):
            del row["first_pcm_ms"]
        return row
    finally:
        await engine.close()


async def replay(model, dest):
    if not (model / "model.bin").is_file():
        raise ValueError("Provide an existing local faster-whisper directory")
    stt = WhisperSTT({"model": str(model.resolve())})
    await stt._ensure_model()
    rows = []
    for case in CASES:
        if "--known-language" in sys.argv:
            stt.language = case[0].split("-")[0]
        row = await trial(stt, *case)
        print(row, flush=True)
        rows.append(row)
    dest.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(replay(Path(sys.argv[1]), Path(sys.argv[2])))
