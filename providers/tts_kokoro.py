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
import threading
from typing import AsyncIterator

import numpy as np

from . import audio
from .base import Field


def _kokoro_installed() -> bool:
    return importlib.util.find_spec("kokoro") is not None


def _edge_installed() -> bool:
    return (importlib.util.find_spec("edge_tts") is not None
            and importlib.util.find_spec("miniaudio") is not None)


class KokoroAyatTTS:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or {}
        self.voice = str(cfg.get("voice") or "hf_alpha").strip() or "hf_alpha"
        try:
            self.speed = max(0.7, min(1.5, float(cfg.get("speed") or 1.0)))
        except (TypeError, ValueError):
            self.speed = 1.0
        self.use_edge_fallback = bool(cfg.get("use_edge_fallback", True))
        self._pipeline = None
        self._pipeline_lang = None
        self._lock = threading.Lock()

    def _synth_pcm_blocking(self, text: str, voice: str) -> bytes:
        from core.tts import normalize_hinglish_urdu, pick_indian_female_edge_voice, _to_numpy

        clean = normalize_hinglish_urdu(text)
        if not clean:
            return b""
        failures = []
        # Only Kokoro's advertised Hindi voices are supported by this adapter.
        # Urdu script needs an Urdu-capable provider; do not silently pronounce it as Hindi.
        urdu = any("\u0600" <= ch <= "\u06ff" for ch in text)
        if voice in ("hf_alpha", "hf_beta") and not urdu and _kokoro_installed():
            try:
                from kokoro import KPipeline
                with self._lock:
                    if self._pipeline is None or self._pipeline_lang != "h":
                        self._pipeline = KPipeline(lang_code="h")
                        self._pipeline_lang = "h"
                    chunks = [_to_numpy(arr) for _, _, arr in
                              self._pipeline(clean, voice=voice, speed=self.speed)
                              if arr is not None and len(arr)]
                if chunks:
                    return audio.to_pcm16(np.concatenate(chunks))
                failures.append("Kokoro returned no audio")
            except Exception as exc:
                failures.append(f"Kokoro failed ({type(exc).__name__})")

        if self.use_edge_fallback and _edge_installed():
            try:
                import edge_tts
                import miniaudio

                default = "hi-IN-SwaraNeural" if voice.startswith("hf_") else voice
                edge_voice = pick_indian_female_edge_voice(text, default)
                rate = f"{round((self.speed - 1) * 100):+d}%"

                async def _fetch() -> bytes:
                    buf = bytearray()
                    comm = edge_tts.Communicate(text, edge_voice, rate=rate)
                    async for msg in comm.stream():
                        if msg.get("type") == "audio":
                            buf.extend(msg["data"])
                    return bytes(buf)

                mp3_bytes = asyncio.run(asyncio.wait_for(_fetch(), timeout=30))
                if not mp3_bytes:
                    raise RuntimeError("EdgeTTS returned no audio")
                decoded = miniaudio.decode(mp3_bytes,
                    output_format=miniaudio.SampleFormat.SIGNED16,
                    nchannels=1, sample_rate=audio.SPEAKER_RATE)
                pcm = np.asarray(decoded.samples, dtype="<i2").tobytes()
                if not pcm:
                    raise RuntimeError("Decoder returned no PCM")
                return pcm
            except Exception as exc:
                failures.append(f"EdgeTTS failed ({type(exc).__name__})")

        raise RuntimeError(
            "AYAT voice unavailable: " + ("; ".join(failures) or
            "install optional kokoro or edge-tts and miniaudio, or select another voice provider.")
        )

    async def speak(self, text: str, voice: str = "") -> AsyncIterator[bytes]:
        use_voice = (voice or self.voice).strip() or "hf_alpha"
        pcm = await asyncio.to_thread(self._synth_pcm_blocking, text, use_voice)
        for piece in audio.chunk(pcm):
            yield piece

    def probe(self) -> tuple[bool, str]:
        if self.voice in ("hf_alpha", "hf_beta") and _kokoro_installed():
            return True, "Kokoro package detected; synthesis not yet tested"
        if self.use_edge_fallback and _edge_installed():
            return True, f"EdgeTTS and decoder detected; network synthesis not yet tested"
        return False, "No compatible Kokoro voice or EdgeTTS + miniaudio decoder available."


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
        Field("voice", "Voice", kind="choice", choices=("hf_alpha", "hf_beta", "hi-IN-SwaraNeural", "ur-IN-GulNeural", "en-IN-NeerjaNeural"), default="hf_alpha", required=False),
        Field("speed", "Speaking speed", kind="number", default=1.0, required=False),
        Field("use_edge_fallback", "Allow EdgeTTS fallback if Kokoro missing", kind="bool", default=True, required=False),
    ),
    "caps": {"audio_out": True},
    "factory": _make,
}


def available() -> bool:
    return _kokoro_installed() or _edge_installed()
