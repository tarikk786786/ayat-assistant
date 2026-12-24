"""Regression tests for queue bounds, tool loops, speech and session liveness."""
import asyncio
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import pytest

from core.adaptive_intelligence import plan_turn
from providers.base import FunctionCall
from providers.engine_pipeline import PipelineEngine, _MAX_TOOL_ROUNDS, _bounded_events
from providers.llm_multibrain import MultiBrainLLM
from test_voice_responsiveness import production_method


def test_social_only_fast_and_tool_schema_preserved():
    for phrase in ("kaisi ho?", "کیسی ہو؟", "कैसी हो?", "Good morning!"):
        assert plan_turn(phrase).task == "fast"
    assert plan_turn("hi, open WhatsApp").task != "fast"
    tool = {"name": "open_app", "parameters": {"type": "object"}}
    with patch("core.multi_brain.chat_with_fallback", return_value={"ok": True, "text": "hello"}) as model:
        MultiBrainLLM().complete([{"role":"user", "content":"kaisi ho?"}], [tool])
        assert "open_app" not in model.call_args.args[0]
        MultiBrainLLM().complete([{"role":"user", "content":"hi, open WhatsApp"}], [tool])
        assert "open_app" in model.call_args.args[0]
        model.return_value = {"ok": True, "text": '{"tool_call":{"name":"open_app","args":{}}}'}
        reply, calls = MultiBrainLLM().complete([{"role":"user", "content":"hi"}], [tool])
        assert not calls and "Rejected unauthorized tool" in reply


def test_stall_keepalive_and_partial_turn():
    runtime = NS(_rx_deadline=10, _clear_stall=Mock())
    method = production_method("_response_progress", _STALL_LIMIT=30)
    method(runtime, NS(server_content=None, data=None))
    assert runtime._rx_deadline == 10
    method(runtime, NS(data=b"audio"))
    assert runtime._rx_deadline > time.monotonic()
    runtime._clear_stall.assert_not_called()
    method(runtime, NS(server_content=NS(turn_complete=True)))
    runtime._clear_stall.assert_called_once()


def test_tool_round_cap_ends_turn():
    async def run():
        sent = []
        async def chat(messages, tools):
            sent.append(tools)
            yield {"tool_calls":[FunctionCall(id="1", name="open_app", args={})]}
        engine = PipelineEngine(NS(caps={"tools":True}, chat=chat))
        engine._rounds = _MAX_TOOL_ROUNDS
        engine._tools = [{"name":"open_app"}]
        await asyncio.wait_for(engine._generate(), .5)
        assert sent == [None]
        events = []
        while not engine._queue.empty():
            events.append(engine._queue.get_nowait())
        assert not any(e.tool_call for e in events)
        assert events[-1].server_content.turn_complete
        await engine.close()
    asyncio.run(run())


def test_timeout_on_silent_stream():
    async def run():
        async def stalled():
            await asyncio.sleep(60)
            yield None
        with pytest.raises(TimeoutError):
            async for _ in _bounded_events(stalled(), .02):
                pass
    asyncio.run(run())


def test_output_language_and_tts_failure_not_retried():
    async def run():
        spoken = []
        async def speak(text, language=None):
            spoken.append((text, language))
            raise RuntimeError("voice unavailable")
            yield b""
        async def chat(messages, tools):
            yield {"text":"कैसी हो? ठीक हूँ। नमस्ते।"}
        engine = PipelineEngine(NS(caps={}, chat=chat), NS(detected_language="en"),
                                NS(speak=speak))
        await engine._generate()
        assert len(spoken) == 1
        assert spoken[0][1] == "hi"
        await engine.close()
    asyncio.run(run())


def test_native_log_burst():
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtTest import QTest
    from gui.widgets import LogWidget
    app = QApplication.instance() or QApplication([])
    widget = LogWidget()
    widget.resize(600, 400)
    widget.show()
    for i in range(100):
        widget.append_log(f"AYAT: phrase {i:03d} " + "Hello! " * 80)
    deadline = time.monotonic() + 2
    while widget._tmr.isActive() and time.monotonic() < deadline:
        QTest.qWait(20)
    assert not widget._tmr.isActive()
    assert "phrase 099" in widget.toPlainText()
    assert len(widget._queue) == 0
    widget.close()
    app.processEvents()
