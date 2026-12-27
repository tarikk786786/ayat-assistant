"""Exercise production voice methods with synthetic PCM and disposable sessions."""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path
import threading
import time
from types import SimpleNamespace as NS
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

import numpy as np
from providers.base import Msg
from providers.engine_pipeline import PipelineEngine


def production_method(name, **globals_):
    # Avoid launching the desktop or loading actual owner's audio/config.
    root = ast.parse((Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8"))
    cls = next(n for n in root.body if isinstance(n, ast.ClassDef) and n.name == "JarvisLive")
    node = next(n for n in cls.body if getattr(n, "name", None) == name)
    scope = {"asyncio": asyncio, "time": time, "np": np, **globals_}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "main.py", "exec"), scope)
    return scope[name]


class VoiceResponsiveness(IsolatedAsyncioTestCase):
    async def test_slow_stt_does_not_block_mic_sender(self):
        started, finish = asyncio.Event(), asyncio.Event()

        async def transcribe(pcm, sample_rate):
            self.assertEqual(sample_rate, 16000)
            self.assertGreater(len(pcm), 1000)
            started.set()
            await finish.wait()
            return "क्या हाल है?"

        engine = PipelineEngine(NS(caps={}), NS(transcribe=transcribe), None)
        engine.auto_turn = True
        engine.send_client_content = AsyncMock()
        loud = np.full(1024, 4000, dtype=np.int16).tobytes()
        quiet = bytes(2048)
        for _ in range(5):
            await engine.send_realtime_input(audio={"data": loud})
        for _ in range(12):
            await engine.send_realtime_input(audio={"data": quiet})
        await asyncio.wait_for(started.wait(), 0.5)
        await asyncio.wait_for(engine.send_realtime_input(audio={"data": loud}), 0.1)
        self.assertGreater(engine._mic_bytes, 0)
        finish.set()
        await asyncio.wait_for(engine._stt_job, 0.5)
        engine.send_client_content.assert_awaited_once()
        self.assertEqual((await engine._queue.get()).server_content.input_transcription.text, "क्या हाल है?")
        await engine.close()

    async def test_continuous_loud_input_is_bounded(self):
        stt = NS(transcribe=AsyncMock(return_value="test"))
        engine = PipelineEngine(NS(caps={}), stt, None)
        engine.auto_turn = True
        engine.send_client_content = AsyncMock()
        loud = np.full(1024, 4000, dtype=np.int16).tobytes()
        for _ in range(480):
            await engine.send_realtime_input(audio={"data": loud})
        self.assertLess(engine._mic_bytes, 16000 * 30 * 2)
        self.assertIsNotNone(engine._stt_job)
        await engine.close()

    async def test_interrupt_discards_old_audio_and_keeps_next_turn(self):
        engine = PipelineEngine(NS(caps={}), None, None)
        old = asyncio.create_task(asyncio.sleep(60))
        engine._gen = old
        await engine._emit(Msg.audio(b"old"))
        await engine._emit(Msg.said("old answer"))
        await engine._emit(Msg.heard("new question"))
        self.assertTrue(engine.interrupt())
        self.assertEqual((await engine._queue.get()).server_content.input_transcription.text, "new question")
        self.assertTrue((await engine._queue.get()).server_content.turn_complete)
        self.assertTrue(engine._queue.empty())
        engine._generate = AsyncMock()
        engine._queue_generation()
        await engine._gen
        engine._generate.assert_awaited_once()
        await asyncio.gather(old, return_exceptions=True)
        self.assertTrue(old.cancelled())
        await engine.close()

    async def test_idle_interrupt_does_not_drop_next_reply(self):
        runtime = NS(_loop=asyncio.get_running_loop(), _receiving_turn=False,
                     audio_in_queue=asyncio.Queue(), _engine=None,
                     set_speaking=Mock(), _visemes=NS(reset=Mock()),
                     _turn_done_event=asyncio.Event(), ui=NS(write_log=Mock()))
        runtime.interrupt = lambda: production_method("interrupt")(runtime)
        runtime.interrupt()
        self.assertFalse(runtime._interrupted)
        self.assertEqual(runtime._playback_epoch, 1)

    async def test_mic_sender_drops_stale_or_muted_frames(self):
        session = NS(send_realtime_input=AsyncMock())
        runtime = NS(out_queue=asyncio.Queue(), ui=NS(muted=False), session=session)
        method = production_method("_send_realtime", inputlock=NS(held=lambda: False),
                                   types=NS(Blob=lambda **kw: kw))
        await runtime.out_queue.put({"data": b"stale", "captured_at": time.monotonic()-2})
        await runtime.out_queue.put({"data": b"fresh", "captured_at": time.monotonic()})
        with patch("core.security_hub.is_permitted", return_value=True):
            task = asyncio.create_task(method(runtime))
            await asyncio.sleep(0.02)
            runtime.ui.muted = True
            await runtime.out_queue.put({"data": b"muted", "captured_at": time.monotonic()})
            await asyncio.sleep(0.02)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(session.send_realtime_input.await_count, 1)
        self.assertEqual(session.send_realtime_input.await_args.kwargs["audio"]["data"], b"fresh")

    async def test_barge_in_keeps_three_confirmed_frames_and_respects_mute(self):
        cb = None

        class FakeMic:
            def __init__(self, **kw):
                nonlocal cb
                cb = kw["callback"]
            def start(self): pass
            def close(self): pass

        rt = NS(out_queue=asyncio.Queue(maxsize=8), ui=NS(muted=False, set_audio_level=Mock()),
                _phone_active=False, _ptt_enabled=False, _ptt_held=False, _wake_enabled=False,
                _awake=True, _is_speaking=True, _speaking_lock=threading.Lock(),
                _echo=NS(is_user_speech=lambda *a: True), interrupt=Mock())
        method = production_method("_listen_audio", inputlock=NS(held=lambda: False),
                                   SEND_SAMPLE_RATE=16000, CHANNELS=1, CHUNK_SIZE=1024,
                                   _pcm_level=lambda pcm: 0.4, sd=NS(InputStream=FakeMic),
                                   get_input_device=lambda: "", audio_devices=NS(resolve=lambda *a: None))
        with patch("core.security_hub.is_permitted", return_value=True):
            task = asyncio.create_task(method(rt))
            for _ in range(100):
                if cb: break
                await asyncio.sleep(.002)
            self.assertIsNotNone(cb)
            for n in (1, 2, 3):
                cb(np.full(1024, n, dtype=np.int16), 1024, None, None)
            await asyncio.sleep(.02)
            rt.interrupt.assert_called_once()
            data = [np.frombuffer(rt.out_queue.get_nowait()["data"], dtype=np.int16)[0] for _ in range(3)]
            self.assertEqual(data, [1, 2, 3])
            rt._echo.strong_voice = True
            cb(np.full(1024, 4, dtype=np.int16), 1024, None, None)
            await asyncio.sleep(0)
            rt.interrupt.assert_called_once()
            cb(np.full(1024, 5, dtype=np.int16), 1024, None, None)
            await asyncio.sleep(0)
            self.assertEqual(rt.interrupt.call_count, 2)
            data = [np.frombuffer(rt.out_queue.get_nowait()["data"], dtype=np.int16)[0] for _ in range(2)]
            self.assertEqual(data, [4, 5])
            rt.interrupt.reset_mock()
            rt.ui.muted = True
            for _ in range(3):
                cb(np.ones(1024, dtype=np.int16), 1024, None, None)
            await asyncio.sleep(.02)
            self.assertTrue(rt.out_queue.empty())
            rt.interrupt.assert_not_called()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_state_signals_only_on_transitions(self):
        rt = NS(_speaking_lock=threading.Lock(), _is_speaking=False,
                _out_latency=.2, ui=NS(muted=False, set_state=Mock()))
        method = production_method("set_speaking", _TAIL_MARGIN=.25)
        for val in (True, True, True, False, False):
            method(rt, val)
        self.assertEqual([a.args[0] for a in rt.ui.set_state.call_args_list], ["SPEAKING", "LISTENING"])
