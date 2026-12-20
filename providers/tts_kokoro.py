"""
providers/tts_kokoro.py — Kokoro-82M (hf_alpha / hf_beta) + EdgeTTS Indian female
voice provider for AYAT.

Integrates core/tts.py into providers/registry.py so the pipeline engine and
desktop/mobile conversation flows can speak in AYAT's Hinglish/Urdu/English
female voice without duplicating TTS code.
"""
from __future__ import annotations

import asyncio
import importlib.util
from typing import AsyncIterator

import numpy as np

from . import audio
from .base import Field


def _kokoro_installed() -> bool:
    return importlib.util.find_spec("kokoro") is not None


def _edge_installed() -> bool:
    return importlib.util.find_spec("edge_tts") is not None


class KokoroAyatTTS:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or {}
        self.voice = str(cfg.get("voice") or "hf_alpha").strip() or "hf_alpha"
        try:
            self.speed = max(0.7, min(1.5, float(cfg.get("speed") or 1.0)))
        except (TypeError, ValueError):
            self.speed = 1.0
        self.use_edge_fallback = bool(cfg.get("use_edge_fallback", True))

    def _synth_pcm_blocking(self, text: str, voice: str) -> bytes:
        from core.tts import normalize_hinglish_urdu

        clean = normalize_hinglish_urdu(text)
        if not clean:
            return b""

        if _kokoro_installed():
            from kokoro import KPipeline

            lang_code = "h" if voice.startswith("h") else "a"
            pipe = KPipeline(lang_code=lang_code)
            chunks: list[np.ndarray] = []
            for _gs, _ps, audio_arr in pipe(clean, voice=voice, speed=self.speed):
                if audio_arr is not None and len(audio_arr) > 0:
                    chunks.append(np.asarray(audio_arr, dtype=np.float32))
            if chunks:
                full = np.concatenate(chunks)
                # Kokoro outputs 24 kHz float32 -> int16 PCM at audio.SPEAKER_RATE (24 kHz)
                pcm16 = np.clip(full * 32767.0, -32768, 32767).astype(np.int16)
                return pcm16.tobytes()

        if self.use_edge_fallback and _edge_installed():
            import io
            import edge_tts

            edge_voice = "en-IN-NeerjaNeural" if voice.startswith("hf_") else voice

            async def _fetch() -> bytes:
                comm = edge_tts.Communicate(clean, edge_voice)
                buf = io.BytesIO()
                async for msg in comm.stream():
                    if msg.get("type") == "audio":
                        buf.write(msg["data"])
                return buf.getvalue()

            mp3_bytes = asyncio.run(_fetch())
            if mp3_bytes:
                try:
                    return audio.wav_to_pcm(mp3_bytes, audio.SPEAKER_RATE)
                except Exception:
                    pass

        raise RuntimeError(
            "Kokoro-82M (`kokoro>=0.9`) is not installed in this Python environment. "
            "Install `kokoro` or enable System voice fallback."
        )

    async def speak(self, text: str, voice: str = "") -> AsyncIterator[bytes]:
        use_voice = (voice or self.voice).strip() or "hf_alpha"
        pcm = await asyncio.to_thread(self._synth_pcm_blocking, text, use_voice)
        for piece in audio.chunk(pcm):
            yield piece

    def probe(self) -> tuple[bool, str]:
        if _kokoro_installed():
            return True, f"Kokoro-82M installed (voice={self.voice}, speed={self.speed}x)"
        if self.use_edge_fallback and _edge_installed():
            return True, f"EdgeTTS fallback ready (en-IN-NeerjaNeural; kokoro package not installed)"
        return False, "Neither `kokoro` nor `edge_tts` is installed in this Python environment."


def _make(cfg: dict) -> KokoroAyatTTS:
    return KokoroAyatTTS(cfg)


PROVIDER = {
    "id": "kokoro_tts",
    "kind": "tts",
    "label": "AYAT Kokoro-82M (Indian Female)",
    "hint": "Offline Kokoro-82M (hf_alpha / hf_beta) with Hindi/Hinglish/Urdu normalization",
    "requires": (),
    "catalog": (
        {
            "id": "hf_alpha",
            "label": "Kokoro hf_alpha (Sweet Indian Female — Default)",
            "note": "offline neural · Hindi/Hinglish/Urdu normalized",
            "local": True,
            "values": {"voice": "hf_alpha", "speed": 1.0},
        },
        {
            "id": "hf_beta",
            "label": "Kokoro hf_beta (Expressive Indian Female)",
            "note": "offline neural · expressive Hinglish",
            "local": True,
            "values": {"voice": "hf_beta", "speed": 1.0},
        },
    ),
    "needs": (
        Field("voice", "Voice", kind="choice", choices=("hf_alpha", "hf_beta", "en-IN-NeerjaNeural"), default="hf_alpha", required=False),
        Field("speed", "Speaking speed", kind="number", default=1.0, required=False),
        Field("use_edge_fallback", "Allow EdgeTTS fallback if Kokoro missing", kind="bool", default=True, required=False),
    ),
    "caps": {"audio_out": True},
    "factory": _make,
}


def available() -> bool:
    return _kokoro_installed() or _edge_installed()
