"""Tests for native Rev31 extensions integrated into Python/PyQt6 ayat-assistant."""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.capability_packs import capability_summary  # noqa: E402
from core.legacy_migration import (  # noqa: E402
    create_encrypted_migration,
    plan_rollback,
    preview_encrypted_migration,
    sanitize_export,
)
from core.native_activity import get_native_activity_snapshot  # noqa: E402
from core.voice_routing_policy import (  # noqa: E402
    AudioDeviceRecovery,
    resolve_voice_route,
    split_speech_chunks,
)

_HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None


class TestNativeRev31Unified(unittest.TestCase):
    def test_voice_routing_and_bluetooth_recovery(self):
        blocked = resolve_voice_route("ur-IN", [{"name": "Male", "gender": "Male", "locale": "ur-IN"}])
        self.assertEqual(blocked["state"], "BLOCKED_NO_EXACT_FEMALE_VOICE")
        self.assertFalse(blocked["spoken"])

        local = resolve_voice_route("hinglish", [{"name": "Swara", "gender": "Female", "locale": "hi-IN"}])
        self.assertEqual(local["state"], "READY_LOCAL_FEMALE_VOICE")
        self.assertEqual(local["voice"], "Swara")

        cloud = resolve_voice_route("hi-IN", [], neural_cloud_authorized=True)
        self.assertEqual(cloud["state"], "READY_AUTHORIZED_NEURAL_CLOUD")

        text_only = resolve_voice_route("en-IN", [], text_reply_consent=True)
        self.assertEqual(text_only["state"], "TEXT_REPLY_ONLY_CONSENTED")

        now = {"t": 0.0}
        bt = AudioDeviceRecovery(max_retries=2, cooldown_s=0.5, _clock=lambda: now["t"])
        bt.select("bt-1")
        self.assertEqual(bt.on_disconnect("A2DP_DROP")["state"], "RECOVERING")
        self.assertFalse(bt.can_retry())
        now["t"] = 0.6
        self.assertTrue(bt.can_retry())
        self.assertEqual(bt.on_disconnect("A2DP_DROP")["state"], "RECOVERING")
        self.assertEqual(bt.on_disconnect("A2DP_DROP")["state"], "BLOCKED_DEVICE_LOST")
        self.assertEqual(bt.on_recovered()["state"], "SELECTED")

        chunks = split_speech_chunks("Assalamu alaikum! यह एक टेस्ट वाक्य है। How are you today Tarik?", 30)
        self.assertGreaterEqual(len(chunks), 2)

    def test_capability_packs_and_emergency_stop_fence(self):
        with mock.patch("core.security_hub.is_emergency_stopped", return_value=False):
            active = capability_summary()
            self.assertEqual(active["primary_app"], "python-pyqt6-native")
            self.assertFalse(active["competing_node_brain"])
            self.assertFalse(active["offline_llm_required"])
            self.assertFalse(active["ollama_required"])
            self.assertGreaterEqual(len(active["packs"]), 12)

        with mock.patch("core.security_hub.is_emergency_stopped", return_value=True):
            stopped = capability_summary()
            for pack in stopped["packs"]:
                if pack["id"] == "native_core":
                    self.assertEqual(pack["effective_state"], "ACTIVE")
                else:
                    self.assertEqual(pack["effective_state"], "FENCED_EMERGENCY_STOP")

    def test_native_activity_snapshot(self):
        snap = get_native_activity_snapshot()
        self.assertEqual(snap["schema"], "ayat.native.activity.rev31")
        self.assertEqual(snap["primary_app"], "python-pyqt6-native")
        self.assertTrue(snap["brain_integrity_ok"])
        self.assertIn("staged_runtimes", snap)

    def test_sanitize_export_strips_secrets(self):
        res = sanitize_export({
            "facts": {
                "city": "Balasore",
                "gemini_api_key": "nope",
                "oauth_token": "nope2",
                "note_secret": "AIzaSyABCDEFGHIJKLMNOPQRSTUVWXYZ123456",
            },
            "notes": [{"id": "n1", "text": "Hello Tarik"}],
            "routines": [{"id": "r1", "name": "Morning brief"}],
        })
        self.assertEqual(res["importedCount"], 3)
        self.assertEqual(len(res["skipped"]), 3)
        sched = next(r for r in res["snapshot"]["records"] if r["type"] == "schedule")
        self.assertFalse(sched["enabled"])

    @unittest.skipUnless(_HAS_CRYPTO, "cryptography package not installed in this environment")
    def test_encrypted_migration_and_rollback(self):
        pw = "NativeUnifiedPass!2026"
        created = create_encrypted_migration({"notes": [{"id": "n1", "text": "Safe note"}]}, pw)
        self.assertEqual(created["envelope"]["format"], "AYAT_ENCRYPTED_RECOVERY_1")
        preview = preview_encrypted_migration(created["envelope"], pw)
        self.assertEqual(preview["sourceDigest"], created["rollbackReceipt"]["sourceDigest"])
        existing = [{"id": "keep-1", "type": "note", "text": "Keep me"}, *preview["snapshot"]["records"]]
        rb = plan_rollback(existing, created["rollbackReceipt"])
        self.assertEqual([r["id"] for r in rb["keep"]], ["keep-1"])
        self.assertEqual(rb["removedCount"], 1)


if __name__ == "__main__":
    unittest.main()
