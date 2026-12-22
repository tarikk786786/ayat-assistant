"""Focused regression tests for source defects; no account or audio device needed."""
from __future__ import annotations

import ast
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from providers import audio, tts_kokoro


class VoiceRepairTests(unittest.TestCase):
    def test_non_wav_bytes_cannot_be_salvaged_as_pcm(self):
        self.assertEqual(audio.wav_to_pcm(b"ID3" + b"fmt " + b"\x00"*30 + b"data" + b"\x00"*100), b"")
        pcm = b"\x01\x00" * 32
        self.assertEqual(audio.wav_to_pcm(audio.to_wav(pcm, audio.SPEAKER_RATE)), pcm)

    def test_kokoro_pipeline_reused(self):
        pipe = Mock(return_value=[("", "", np.array([0.1, -0.1]))])
        factory = Mock(return_value=pipe)
        fake = SimpleNamespace(KPipeline=factory)
        with patch.dict(sys.modules, {"kokoro": fake}), patch.object(tts_kokoro, "_kokoro_installed", return_value=True):
            voice = tts_kokoro.KokoroAyatTTS()
            self.assertTrue(voice._synth_pcm_blocking("Namaste", "hf_alpha"))
            self.assertTrue(voice._synth_pcm_blocking("Namaste", "hf_beta"))
        factory.assert_called_once_with(lang_code="h")
        self.assertEqual(pipe.call_count, 2)

    def test_urdu_and_hindi_edge_use_decoder_not_wav(self):
        calls = []
        class Communicate:
            def __init__(self, text, voice, **kwargs):
                calls.append((text, voice, kwargs))
            async def stream(self):
                yield {"type": "audio", "data": b"compressed"}
        decode = Mock(return_value=SimpleNamespace(samples=[1, -1]))
        fake = SimpleNamespace(decode=decode, SampleFormat=SimpleNamespace(SIGNED16="s16"))
        with patch.dict(sys.modules, {"edge_tts": SimpleNamespace(Communicate=Communicate), "miniaudio": fake}), \
             patch.object(tts_kokoro, "_kokoro_installed", return_value=False), \
             patch.object(tts_kokoro, "_edge_installed", return_value=True), \
             patch.object(audio, "wav_to_pcm", side_effect=AssertionError("not WAV")):
            voice = tts_kokoro.KokoroAyatTTS()
            for text in ("السلام علیکم", "नमस्ते"):
                self.assertEqual(voice._synth_pcm_blocking(text, "hf_alpha"), b"\x01\x00\xff\xff")
        self.assertEqual([x[1] for x in calls], ["ur-IN-GulNeural", "hi-IN-SwaraNeural"])
        self.assertEqual(decode.call_count, 2)
        decode.assert_called_with(b"compressed", output_format="s16", nchannels=1, sample_rate=24000)


    def test_real_mp3_decoder_when_installed(self):
        import base64
        import importlib.util
        if importlib.util.find_spec("miniaudio") is None:
            self.skipTest("miniaudio not installed")
        # Original synthetic 440 Hz tone fixture (not speech or a network response).
        payload = base64.b64decode(
            "SUQzBAAAAAAAIlRTU0UAAAAOAAADTGF2ZjYxLjcuMTAzAAAAAAAAAAAAAAD/80TEABJ4anw/WBgAC7ZJaAztnbD13q"
            "nWO47wF/DOc0nM5TGEtGimxOH5fLKSkpKSkpMATB8HwffUCHB8/lAxKcoH+Hvf0e/o9/8MA+frAgIaAf5T39BBCCDC"
            "CAAAAI3/80TECRTpPoRXm2gAxZ7dT7phakdsVDBaeGDA0qO+KzJQwts9vXz4E1BaQnv47hhhhib/jlHCZD2Ht/5iXS"
            "6ZF4vf/mJdLqSRkj/BURBUFf+WCoKiI8CtYE4zvmABACL/80TECBQYWiQB3wAAAgA0wBAAHMBZA8DA4go4wG4EXMDJ"
            "BbDQZSgoxQwFnMDfA5DAdQG4wH8A8MAIAHTABgAcHABqVTBoGs//7P/////V+n7PZ/q9Cq8MNbUABIAmBgP/80TECh"
            "DgWhwA7/RARh6QJvTfJkcApgQIPiaPwuRmFKgg5+JhpzZigxZtFRU7X4ct4f/ps/v/06aEWf61Kq0FPs7Dv/9Oik4E"
            "ezAAwBEDACRgFACIYEQCFGCwAZhhHwT/80TEGRZ4WhwBXxAAOGCaBKxiCIayZsG2vGJWC2Rh7wO4YHMBOGABAP5gQo"
            "COYBOAQjwAWouXbWPPa//os93q9H/92uqnr+jtPf6/FtH//8bY0iBnErIDHAaRgDDv63v/80TEEhbycpQBmmgAIWn/"
            "hIBMB4f4mY9yXHJ/49CgOclzf/8ehcNCXL5v//koXDQvl83Ln//5cQL5fTLhogX////00y4ggbppmiCBv//4fBABh8"
            "EAGH0P1AIF0sDURxP/80TECRPKqnwBlGgAsteAANAGItwrgHUCvfjFC0heR3f4jQwxNGFHr/5kPYljEepr/+cLxssu"
            "sr//SdaLUl///0Va9Wir///+ZLmKSRkiiYpJGSpMQU1FMy4xMDCqqqo="
        )
        class Communicate:
            def __init__(self, *_args, **_kwargs):
                pass
            async def stream(self):
                yield {"type": "audio", "data": payload}
        with patch.dict(sys.modules, {"edge_tts": SimpleNamespace(Communicate=Communicate)}), \
             patch.object(tts_kokoro, "_kokoro_installed", return_value=False), \
             patch.object(tts_kokoro, "_edge_installed", return_value=True):
            pcm = tts_kokoro.KokoroAyatTTS()._synth_pcm_blocking("नमस्ते", "hf_alpha")
        samples = np.frombuffer(pcm, dtype="<i2")
        self.assertGreater(len(samples), 1000)
        self.assertGreater(np.max(np.abs(samples.astype(np.int32))), 100)


class DispatchRepairTests(unittest.TestCase):
    def test_action_plugin_blocked_and_resume(self):
        from core.action_loader import ActionRecord, ActionRegistry
        from core.plugin_loader import PluginRecord, PluginRegistry
        handler, plugin = Mock(return_value="executed"), Mock(return_value="executed")
        ar = ActionRegistry({"x": ActionRecord("x", handler=handler, valid=True)}, print)
        pr = PluginRegistry({"x": PluginRecord("x", run=plugin, valid=True)}, print)
        with patch("core.security_hub.is_emergency_stopped", return_value=True):
            for registry in (ar, pr):
                self.assertIn("emergency stop", registry.run("x", {}))
        handler.assert_not_called()
        plugin.assert_not_called()
        with patch("core.security_hub.is_emergency_stopped", side_effect=OSError):
            self.assertIn("emergency stop", ar.run("x", {}))
            self.assertIn("emergency stop", pr.run("x", {}))
        with patch("core.security_hub.is_emergency_stopped", return_value=False), \
             patch("core.plugin_loader.get_plugin_enabled", return_value=True):
            self.assertEqual(ar.run("x", {}), "executed")
            self.assertEqual(pr.run("x", {}), "executed")

    def test_native_voice_dispatch_stops_before_accessing_arguments(self):
        tree = ast.parse((Path(__file__).resolve().parents[1]/"main.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "JarvisLive")
        method = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "_execute_tool")
        ns = {"types": SimpleNamespace(FunctionResponse=lambda **kw: kw)}
        exec(compile(ast.Module(body=[method], type_ignores=[]), "<dispatch>", "exec"), ns)
        with patch("core.security_hub.is_emergency_stopped", return_value=True):
            result = asyncio.run(ns["_execute_tool"](SimpleNamespace(session=None), SimpleNamespace(name="save_memory", id="test")))
        self.assertIn("emergency stop", result["response"]["result"])
