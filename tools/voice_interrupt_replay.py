"""Replay synthetic microphone frames into AYAT's actual callback. No sound device is opened."""

from __future__ import annotations

import asyncio
import json
import sys
import threading
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main
from core.echo import EchoGuard
from providers.base import Msg
from providers.engine_pipeline import PipelineEngine
from tools.voice_replay import NoCloud, speech


def controller(engine):
    app = main.JarvisLive.__new__(main.JarvisLive)
    app.ui = Mock(muted=False)
    app._is_speaking = True
    app._speaking_lock = threading.Lock()
    app._wake_enabled = app._phone_active = app._ptt_enabled = False
    app._interrupted = app._vision_close_pending = False
    app._echo = EchoGuard()
    app._last_out_logged = ""
    app._session_log = []
    app._dashboard = None
    app._asst_name = "AYAT"
    app._out_latency = 0.05
    app.audio_in_queue = asyncio.Queue()
    app.out_queue = asyncio.Queue()
    app._visemes = Mock()
    app._turn_done_event = asyncio.Event()
    app.session = app._engine = engine
    return app


async def overlap(prompt, start, echo=False, *, clip=None, noise_rms=0, playback=None, delay_ms=0, echo_gain=0.15,
                  packet_ms=64):
    # Keep a reference of the most recent 1.5 seconds even though frames
    # are replayed faster than wall clock.
    if playback is None:
        playback = np.frombuffer(
            speech("en-us+f3", "One two three four five six seven eight nine ten.", 24000), "<i2"
        )
    if clip is None:
        clip = speech("en-us", prompt) if prompt else bytes(32000)
    user = np.frombuffer(clip, "<i2")
    rng = np.random.default_rng(2026)
    active = np.flatnonzero(np.abs(user.astype(float)) > 655)
    onset = int(active[0]) if len(active) else 0
    app = controller(Mock())
    app.audio_in_queue.put_nowait(b"queued")
    with (
        patch.object(main.sd, "InputStream") as device,
        patch.object(main.audio_devices, "resolve"),
        patch.object(main, "get_input_device", return_value=""),
        patch.object(main.inputlock, "held", return_value=False),
        patch("core.call_manager.CALL_MANAGER.is_active_or_connecting", return_value=False),
        patch("core.security_hub.is_permitted", return_value=True),
    ):
        listener = asyncio.create_task(app._listen_audio())
        try:
            async with asyncio.timeout(2):
                while not device.return_value.start.called:
                    if listener.done():
                        await listener
                        raise RuntimeError("Microphone listener stopped before startup")
                    await asyncio.sleep(0.001)
            callback = device.call_args.kwargs["callback"]
            delay = None
            cursor = 0
            packet = round(packet_ms * 24)
            if packet <= 0:
                raise ValueError("Playback packet size must be positive")
            for i in range(start + len(user) // 1024 + 1):
                while cursor < (i + 1) * 1536:
                    ref = np.take(playback, np.arange(cursor, cursor + packet), mode="wrap")
                    app._echo.note_output(ref, 24000, main._pcm_level(ref))
                    cursor += packet
                app._echo._hist = app._echo._hist[-max(1, 36000 // packet):]
                offset = i * 1536 - round(delay_ms * 24)
                indices = np.arange(1536) + offset
                source = np.take(playback, indices, mode="wrap")
                source[indices < 0] = 0
                mic = np.interp(np.arange(1024) * 1.5, np.arange(1536), source) * (echo_gain if echo else 0)
                if noise_rms:
                    mic += rng.normal(0, noise_rms, 1024)
                j = (i - start) * 1024
                if j >= 0:
                    part = user[j : j + 1024]
                    mic[: len(part)] += part
                callback(np.clip(mic, -32768, 32767).astype("<i2").reshape(-1, 1), 1024, None, None)
                await asyncio.sleep(0)
                if app._interrupted:
                    delay = round((i + 1 - start) * 64 - onset / 16)
                    break
            return {
                "prompt": prompt,
                "pre_roll_ms": start * 64,
                "echo": echo,
                "trigger_ms": delay,
                "queue_drained": app.audio_in_queue.empty(),
            }
        finally:
            listener.cancel()
            await asyncio.gather(listener, return_exceptions=True)


class PausingVoice:
    async def speak(self, text):
        yield b"first"
        await asyncio.Event().wait()


async def recovery(cancel):
    engine = PipelineEngine(NoCloud(), tts=PausingVoice())
    engine.set_quick_handler(lambda _: "It is noon.")
    app = controller(engine)
    receiver = asyncio.create_task(app._receive_audio())
    try:
        await engine.send_owner_text("what time is it")
        assert await asyncio.wait_for(app.audio_in_queue.get(), 2) == b"first"
        if cancel:
            pending = engine._gen
            app.interrupt()
            await asyncio.gather(pending, return_exceptions=True)
        else:
            # A normally completed turn establishes the positive control.
            engine._gen.cancel()
            await asyncio.gather(engine._gen, return_exceptions=True)
            await engine._emit(Msg.turn_end())
            await asyncio.wait_for(app._turn_done_event.wait(), 2)
            app._turn_done_event.clear()
        await asyncio.sleep(0)  # let any cancellation boundary reach the receiver
        app._turn_done_event.clear()
        await engine._emit(Msg.heard("time"))
        await engine._emit(Msg.audio(b"next"))
        await engine._emit(Msg.turn_end())
        await asyncio.wait_for(app._turn_done_event.wait(), 2)
        return not app.audio_in_queue.empty() and app.audio_in_queue.get_nowait() == b"next"
    finally:
        receiver.cancel()
        await asyncio.gather(receiver, return_exceptions=True)
        await engine.close()


async def run():
    cases = [
        await overlap(p, n, e)
        for p in ("Stop", "Please stop talking right now", "")
        for n in (0, 10, 20, 30)
        for e in (False, True)
    ]
    results = {
        "overlap": cases,
        "control_reply": await recovery(False),
        "first_reply_after_cancel": await recovery(True),
    }
    Path(sys.argv[1]).write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(run())
