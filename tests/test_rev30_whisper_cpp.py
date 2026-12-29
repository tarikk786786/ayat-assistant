"""Tests for Rev30 SHA-256 runtime pins and whisper.cpp + Silero VAD STT backend."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.runtime_pins import (  # noqa: E402
    default_rev30_runtime_dir,
    validate_runtime_pins,
    verify_router_binary,
    verify_speech_runtime,
)
from providers.stt_whisper import WhisperSTT, _NON_SPEECH_RE, _safe_whisper_env  # noqa: E402


class TestRev30RuntimePinsAndWhisperCpp(unittest.TestCase):
    def test_validate_runtime_pins_rejects_bad_entries(self):
        with self.assertRaises(ValueError):
            validate_runtime_pins({"schema": 2, "target": "win32-x64", "speechOnly": True, "files": []})
        with self.assertRaises(ValueError):
            validate_runtime_pins({
                "schema": 1,
                "target": "win32-x64",
                "speechOnly": True,
                "files": [
                    {"path": "whisper/../evil.exe", "bytes": 10, "sha256": "a" * 64},
                ],
            })
        with self.assertRaises(ValueError):
            validate_runtime_pins({
                "schema": 1,
                "target": "win32-x64",
                "speechOnly": True,
                "files": [
                    {"path": "whisper/whisper-cli.exe", "bytes": 10, "sha256": "a" * 64},
                    {"path": "models/ggml-base.bin", "bytes": 10, "sha256": "b" * 64},
                    {"path": "models/ggml-silero-v6.2.0.bin", "bytes": 10, "sha256": "c" * 64},
                ],
            })

    def test_safe_whisper_env_strips_secrets(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "super-secret", "OMNIROUTE_CLIENT_KEY": "rk-123"}, clear=False):
            env = _safe_whisper_env()
            self.assertNotIn("GEMINI_API_KEY", env)
            self.assertNotIn("OMNIROUTE_CLIENT_KEY", env)

    def test_non_speech_filter(self):
        self.assertIsNotNone(_NON_SPEECH_RE.match("[BLANK_AUDIO]"))
        self.assertIsNotNone(_NON_SPEECH_RE.match(" (silence). "))
        self.assertIsNone(_NON_SPEECH_RE.match("Assalamu alaikum Tarik"))

    def test_verify_staged_runtime_and_router_if_present(self):
        rt = default_rev30_runtime_dir()
        if not rt.is_dir():
            self.skipTest("Rev30 runtime not staged in %LOCALAPPDATA%/AYAT/runtime/rev30")
        res = verify_speech_runtime(rt)
        self.assertTrue(res["ok"], res)
        self.assertGreaterEqual(res["files"], 15)
        self.assertIsNotNone(res["vad_model"])
        r_res = verify_router_binary(rt / "router")
        self.assertTrue(r_res["ok"], r_res)
        self.assertEqual(r_res["version"], "3.8.56")

    def test_whisper_cpp_probe_and_mock_transcribe(self):
        with tempfile.TemporaryDirectory() as td:
            cli = Path(td) / "whisper-cli.exe"
            model = Path(td) / "ggml-base.bin"
            vad = Path(td) / "ggml-silero-v6.2.0.bin"
            cli.write_bytes(b"fake")
            model.write_bytes(b"fake")
            vad.write_bytes(b"fake")
            stt = WhisperSTT({
                "backend": "whisper_cpp",
                "whisper_cli_path": str(cli),
                "whisper_model_path": str(model),
                "vad_model_path": str(vad),
                "language": "en",
            })
            ok, msg = stt.probe()
            self.assertTrue(ok)
            self.assertIn("Silero VAD", msg)

            def fake_run(args, cwd, env, stdin, capture_output, timeout, check, creationflags):
                self.assertIn("--vad", args)
                self.assertIn("--vad-model", args)
                idx = args.index("-of")
                Path(args[idx + 1] + ".txt").write_text("Hello Tarik", encoding="utf-8")
                return mock.Mock(returncode=0, stdout=b"", stderr=b"")

            pcm = b"\x01\x00" * 8000
            with mock.patch("providers.stt_whisper.subprocess.run", side_effect=fake_run):
                text = stt._whisper_cpp_blocking(pcm, 16_000)
            self.assertEqual(text, "Hello Tarik")

    def test_real_whisper_cpp_on_rev30_fixture_if_present(self):
        rt = default_rev30_runtime_dir()
        fixture = Path(r"c:\Users\tarik\Downloads\Compressed\AYAT-Rev30-Windows-x64\app\fixtures\voice\english_slt_diagnostic.wav")
        if not (rt / "whisper" / "whisper-cli.exe").is_file() or not fixture.is_file():
            self.skipTest("Staged whisper-cli.exe or diagnostic WAV not available")
        import wave
        with wave.open(str(fixture), "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
            sr = wf.getframerate()
        stt = WhisperSTT({"backend": "whisper_cpp", "language": "en"})
        text = stt._whisper_cpp_blocking(pcm, sr, timeout_s=60.0)
        self.assertTrue(len(text) > 5, f"Unexpected empty transcript: {text!r}")


if __name__ == "__main__":
    unittest.main()
