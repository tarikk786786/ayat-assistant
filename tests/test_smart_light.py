"""Offline command, routing and evidence tests. No real device changes."""
from __future__ import annotations

import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from core import multi_brain as mb, outcome
from core.adaptive_intelligence import plan_turn
from core.quick_commands import Command, answer, parse
from providers.engine_pipeline import PipelineEngine
from providers.llm_multibrain import MultiBrainLLM


@pytest.mark.parametrize("text,command", [
    ("Hey AYAT, please open Chrome!", Command("open_app", "Google Chrome")),
    ("آیت، کروم کھولو", Command("open_app", "Google Chrome")),
    ("आयत, ज़रा कैलकुलेटर खोलो।", Command("open_app", "Calculator")),
    ("notepad khol do", Command("open_app", "Notepad")),
    ("set volume to 0%", Command("volume", "0")),
    ("वॉल्यूम ४० कर दो", Command("volume", "40")),
    ("والیوم ۲۵ کر دو", Command("volume", "25")),
    ("volume 100 percent karo", Command("volume", "100")),
    ("volume 101", Command("ask_volume")),
    ("set the volume", Command("ask_volume")),
    ("کتنے بجے ہیں؟", Command("time")),
    ("aaj ki tareekh", Command("date")),
    ("आज कौन सा दिन है?", Command("day")),
])
def test_local_grammar(text, command):
    assert parse(text) == command


@pytest.mark.parametrize("text", [
    "don't open Chrome", "chrome mat kholo", "क्रोम मत खोलो", "کروم مت کھولو",
    "if I say open Chrome", "open Chrome and log in", "open Chrome\nopen Notepad",
    "open chrome.exe", "open chrom", "open https://example.org", "tell me about Firefox",
    "volume up by 10", "volume -5", "volume 4.5", "volume 10 then 50", "set volume to 10 tomorrow",
    "open calculator and show my files", "what time is it in London?", "shutdown", "call Tarik",
])
def test_never_auto_execute_partial_or_compound_commands(text):
    assert parse(text) is None


def test_clock_and_calendar_use_device_time():
    run = Mock()
    for hour, expected in ((0, "12:05 AM"), (12, "12:05 PM"), (17, "5:05 PM")):
        now = datetime(2025, 1, 6, hour, 5)
        assert expected in answer(parse("time"), run, style="english_indian", now=now)
        assert "सोमवार" in answer(parse("what day is it"), run, style="hindi", now=now)
        assert "06-01-2025" in answer(parse("date today"), run, style="urdu", now=now)
    answer(parse("volume 200"), run, style="hinglish_indian")
    run.assert_not_called()


def test_status_is_not_a_promise():
    run = Mock(return_value=outcome.started("open_app", app="Firefox"))
    assert answer(parse("launch firefox"), run, style="english_indian") == "Opening Firefox."
    run.assert_called_once_with("open_app", {"app_name": "Firefox", "local_only": True})
    for response in ("Done.", outcome.unverified("computer_settings", "unavailable"),
                     outcome.done("computer_settings", volume=80, verified=True),
                     outcome.done("computer_settings", volume=20, verified=False)):
        run.return_value = response
        assert "couldn't confirm" in answer(parse("volume 20"), run, style="english_indian")
    run.return_value = outcome.done("computer_settings", volume=20, verified=True)
    assert "20%" in answer(parse("volume 20"), run, style="english_indian")


def test_volume_mismatch_is_unverified():
    from actions import computer_settings as cs
    with patch.object(cs, "_PYAUTOGUI", True), patch.object(cs, "volume_get", side_effect=[30, 30]), \
            patch.object(cs, "volume_set") as change, patch.object(cs, "push_undo"):
        result = cs.computer_settings({"action": "volume_set", "value": 50})
        assert "status=unverified" in result and "volume=30" in result
        change.assert_called_once_with(50)


def test_speech_pipeline_local_and_injected_turns():
    async def scenario():
        provider = MultiBrainLLM()
        provider.complete = Mock(return_value=("model response", []))
        stt = SimpleNamespace(transcribe=AsyncMock(return_value="chrome kholo"))
        engine = PipelineEngine(provider, stt=stt)
        handler = Mock(return_value="Opening Chrome.")
        engine.set_quick_handler(handler)
        engine._speak = AsyncMock()
        engine._mic = [bytes(3200)]
        await engine.flush_microphone()
        await engine._gen
        handler.assert_called_once_with(Command("open_app", "Google Chrome"))
        provider.complete.assert_not_called()
        engine._speak.assert_awaited_once_with("Opening Chrome.")
        assert engine._history[-1]["content"] == "Opening Chrome."
        await engine.send_client_content(turns={"role":"user","parts":[{"text":"chrome kholo"}]})
        await engine._gen
        provider.complete.assert_called_once()
        assert handler.call_count == 1
        await engine.send_owner_text("explain photosynthesis")
        await engine._gen
        assert provider.complete.call_count == 2
        assert handler.call_count == 1
        await engine.close()
    asyncio.run(scenario())


def test_stale_attachment_does_not_force_vision():
    old = {"role": "user", "content": [{"type":"image", "data":"earlier-photo"}]}
    messages = [old, {"role":"assistant", "content":"A cat"}, {"role":"user", "content":"شکریہ۔"}]
    with patch.object(mb, "chat_with_fallback", return_value={"ok":True,"text":"welcome"}) as chat:
        MultiBrainLLM().complete(messages)
        assert chat.call_args.kwargs["images"] is None
        assert chat.call_args.kwargs["task_type"] == "fast"
        assert "earlier-photo" not in chat.call_args.args[0]
        MultiBrainLLM().complete([old])
        assert chat.call_args.kwargs["task_type"] == "vision"
        assert chat.call_args.kwargs["images"] == old["content"]


def test_routing_uses_one_read_per_chain_and_honors_changes():
    with patch.object(mb, "_provider_settings", side_effect=[{"provider_groq_api_key":"test-fixture"}, {}]) as load, \
            patch.object(mb, "_cooldowns", {}), patch.dict("os.environ", {}, clear=True):
        assert "groq" in mb.select_provider_chain("fast")
        assert "groq" not in mb.select_provider_chain("fast")
        assert load.call_count == 2


def test_transient_provider_is_skipped_and_recovers():
    with patch.object(mb, "_get_keys", return_value=["test-fixture"]), patch.object(mb, "_cooldowns", {}), \
            patch.object(mb, "_shared_system_prompt", return_value=""), patch.object(mb, "_record_stat"), \
            patch("httpx.Client") as client, patch("core.multi_brain.time.monotonic", return_value=50) as clock:
        post = client.return_value.__enter__.return_value.post
        post.return_value.status_code = 503
        assert not mb.chat_with_fallback("hello", task_type="fast", max_attempts=1)["ok"]
        assert "groq" not in mb.select_provider_chain("fast")
        clock.return_value = 66
        assert mb.select_provider_chain("fast")[0] == "groq"


def test_multilingual_memory_and_latest_tie():
    from memory import memory_manager as mm
    facts = {"profile": {"old_city": {"updated": "2024-05-01", "value":"Delhi"},
                         "current_city":{"updated":"2025-01-01", "value":"Balasore"}}}
    with patch.object(mm, "load_memory", return_value=facts):
        for text in ("mera shehar", "मेरा शहर", "میرا شہر", "my city"):
            result = mm.search_memory(text, limit=1)
            assert "Balasore" in result and "Delhi" not in result


def test_full_words_and_current_information():
    assert plan_turn("कोडित").task != "coding"
    assert plan_turn("कोडिंग").task == "coding"
    assert plan_turn("look at my plan").task == "reasoning"
    for text in ("mausam", "news", "बारिश", "خبریں", "ताज़ा", "Balasore तापमान"):
        assert plan_turn(text).fresh


@pytest.mark.parametrize("pid,task,images,model", [
    ("openrouter", "vision", [{"data":"sample"}], "google/gemma-4-26b-a4b-it:free"),
    ("nvidia", "fast", None, "google/gemma-3-4b-it"),
    ("nvidia", "reasoning", None, "google/gemma-3-12b-it"),
    ("nvidia", "vision", [{"data":"sample"}], "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"),
])
def test_provider_model_matches_input(pid, task, images, model):
    with patch.object(mb, "select_provider_chain", return_value=[pid]), \
            patch.object(mb, "_shared_system_prompt", return_value=""), \
            patch.object(mb, "_record_stat") as record, patch.object(mb, "_next_key", return_value="fixture"), \
            patch("httpx.Client") as client:
        post = client.return_value.__enter__.return_value.post
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"choices":[{"message":{"content":"OK"}}]}
        result = mb.chat_with_fallback("hello", task_type=task, images=images)
        assert post.call_args.kwargs["json"]["model"] == result["model"] == model
        assert record.call_args.args[-1] == model


def test_image_only_turn_has_its_own_instruction():
    prompt, _, images = MultiBrainLLM()._extract_prompt([
        {"role": "user", "content": "old request"},
        {"role": "assistant", "content": "old answer"},
        {"role": "user", "content": [{"type":"image", "data":"new"}]},
    ])
    assert prompt.endswith("user: Describe the image.") and images[0]["data"] == "new"


@pytest.mark.parametrize("payload,valid", [
    ('{"level":20}', True), ('{"level":"20"}', False), ('{"level":false}', False),
    ('{"level":101}', False), ('{"level":20,"extra":true}', False), ("broken", False),
])
def test_nested_tool_fields(payload, valid):
    tools = [{"type":"function", "function":{"name":"set_level", "parameters":{
        "required":["level"], "additionalProperties":False,
        "properties":{"level":{"type":"INTEGER", "minimum":0, "maximum":100}},
    }}}]
    response = '{"tool_call":{"name":"set_level","args":' + payload + '}}'
    with patch.object(mb, "chat_with_fallback", return_value={"ok":True,"text":response}):
        reply, calls = MultiBrainLLM().complete([{"role":"user","content":"test"}], tools)
        assert bool(calls) == valid
        assert not reply if valid else "tool" in reply


def test_vision_pipeline_is_explicit_and_probe_respects_eligibility():
    with patch.object(mb, "select_provider_chain", return_value=[]) as routing:
        standard = MultiBrainLLM()
        assert not standard.probe()[0]
        assert not standard.probe(check_vision=True)[0]
        vision = MultiBrainLLM({"task": "vision"})
        routing.return_value = ["gemini"]
        assert not vision.probe()[0]
        routing.return_value = ["openrouter"]
        assert vision.probe()[0]
        image = [{"inline_data": {"mime_type": "image/jpeg", "data": "c2FtcGxl"}}]
        assert "c2FtcGxl" not in str(PipelineEngine(standard)._to_content(image))
        content = PipelineEngine(vision)._to_content(image)
        assert content[0]["image_url"]["url"] == "data:image/jpeg;base64,c2FtcGxl"
