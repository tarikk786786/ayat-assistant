"""Offline policy tests for real production Life Intelligence code.

No real credentials, location, network, microphone or Qt required. Existing
Windows runtime + provider tests remain necessary.
"""
from __future__ import annotations

import ast
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, AsyncMock

from core import life_intelligence as life
from core.settings_service import default_settings, update_settings

IST = timezone(timedelta(hours=5, minutes=30))
BASE = Path(__file__).resolve().parent.parent


def at(hour, minute=0, day=21):
    return datetime(2026, 12, day, hour, minute, tzinfo=IST)


def decide(now, events=None, **kwargs):
    cfg = kwargs.pop("cfg", default_settings())
    return life.candidates(cfg, now, events or {}, ready=kwargs.pop("ready", True),
                           idle_seconds=kwargs.pop("idle_seconds", 900),
                           stopped=kwargs.pop("stopped", False), **kwargs)


class PolicyTests(unittest.TestCase):
    def test_morning_meal_and_evening_boundaries(self):
        self.assertEqual(decide(at(8))[0].kind, "breakfast")
        self.assertFalse(decide(at(7, 59)))
        self.assertFalse(decide(at(9, 30)))
        self.assertEqual(decide(at(13))[0].kind, "lunch")
        self.assertEqual(decide(at(20))[0].kind, "dinner")
        self.assertEqual(decide(at(22, 30))[0].kind, "bedtime")
        self.assertFalse(decide(at(23, 30)))
        self.assertFalse(decide(at(2)))
        self.assertIn("whether", decide(at(8))[0].instruction)

    def test_sleep_cross_midnight_custom_schedule(self):
        cfg = default_settings()
        cfg.update(life_bedtime="00:15", life_quiet_start="02:00", life_quiet_end="06:00")
        a, b = decide(at(23, 55), cfg=cfg)[0], decide(at(0, 20, day=22), cfg=cfg)[0]
        self.assertEqual(a.key, b.key)

    def test_breakfast_completion_is_explicit_and_current_day(self):
        now = at(8, 15)
        self.assertFalse(decide(now, {"breakfast_done": at(8).timestamp()}))
        self.assertEqual(decide(now, {"breakfast_done": at(8, day=20).timestamp()})[0].kind, "breakfast")
        self.assertEqual(decide(now, {"breakfast_done": at(9).timestamp()})[0].kind, "breakfast")

    def test_expression_is_not_inferred(self):
        now = at(10)
        self.assertFalse(decide(now))
        self.assertEqual(decide(now, {"feeling_upset": now.timestamp()})[0].kind, "support")
        self.assertEqual(decide(now, {"resume_help_later": now.timestamp()})[0].kind, "resume_help")

    def test_context_ranking_and_uncertain_weather(self):
        now = at(8)
        events = {"going_out": now.timestamp(), "hungry": now.timestamp()}
        result = decide(now, events, rain_probability=84)
        self.assertEqual(result[0].kind, "going_out")
        self.assertIn("84%", result[0].instruction)
        self.assertIn("daily forecast", result[0].instruction)
        for invalid in (None, "bad", True, float("nan"), 101, -1):
            self.assertNotIn("rain probability", decide(now, events, rain_probability=invalid)[0].instruction)
        self.assertEqual(decide(now, {"hungry": now.timestamp()})[0].kind, "breakfast")
        self.assertFalse(decide(now, {"not_hungry": now.timestamp()}))

    def test_disabled_and_quiet_gates_192_scenarios(self):
        # 24 hours x eight independent guard conditions. No alerts may escape.
        for hour in range(24):
            now = at(hour, 15)
            events = {"going_out": now.timestamp(), "hungry": now.timestamp()}
            for kind in ("stopped", "not_ready", "active", "routine_quiet",
                         "busy", "sleeping", "space", "disabled"):
                with self.subTest(hour=hour, guard=kind):
                    cfg = default_settings()
                    params = {}
                    state = dict(events)
                    if kind == "stopped": params["stopped"] = True
                    if kind == "not_ready": params["ready"] = False
                    if kind == "active": params["idle_seconds"] = 5
                    if kind == "routine_quiet": params["routine_quiet"] = True
                    if kind == "busy": state["busy"] = now.timestamp()
                    if kind == "sleeping": state["going_to_sleep"] = now.timestamp()
                    if kind == "space": state["asked_for_space"] = now.timestamp()
                    if kind == "disabled": cfg["life_intelligence_enabled"] = False
                    self.assertFalse(decide(now, state, cfg=cfg, **params))

    def test_settings_validated_atomically(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            vals = update_settings({"life_bedtime": "00:05"}, path=path, strict=True)
            self.assertEqual(vals["life_bedtime"], "00:05")
            prior = path.read_bytes()
            for invalid in ("7:00", "24:00", "09:99", None, "tomorrow"):
                with self.assertRaises(ValueError):
                    update_settings({"life_bedtime": invalid}, path=path, strict=True)
                self.assertEqual(path.read_bytes(), prior)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "life.db"
        self.now = at(8)
        self.cfg = default_settings()
        for target, value in (("core.life_intelligence._current_config", self.cfg),
                              ("core.security_hub.is_emergency_stopped", False),
                              ("core.security_hub.is_permitted", False)):
            mock = patch(target, return_value=value)
            mock.start(); self.addCleanup(mock.stop)

    def reserve(self, now=None):
        return life.reserve_next(ready=True, idle_seconds=900, now=now or self.now, path=self.path)

    def test_concurrent_single_reservation_and_restart(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.reserve(), range(16)))
        claims = [item for item in results if item]
        self.assertEqual(len(claims), 1)
        life.finish_offer(claims[0], "submitted_to_live_session", path=self.path)
        self.assertIsNone(self.reserve(at(8, 45)))
        state = life.status(path=self.path, now=self.now)
        self.assertEqual(state["recent_offers"][0]["status"], "submitted_to_live_session")
        self.assertEqual(self.reserve(at(13)).kind, "lunch")

    def test_observation_persistence_and_opposites(self):
        life.record_event("busy", now=self.now, path=self.path)
        self.assertIsNone(self.reserve())
        life.record_event("available", now=self.now, path=self.path)
        life.record_event("breakfast_done", now=self.now, path=self.path)
        self.assertIsNone(self.reserve())
        life.forget_context(path=self.path)
        self.assertEqual(self.reserve().kind, "breakfast")
        with self.assertRaises(ValueError):
            life.record_event("run_command", now=self.now, path=self.path)

    def test_revalidate_after_user_updates(self):
        decision = self.reserve()
        self.assertTrue(life.still_relevant(decision, ready=True, idle_seconds=900, now=self.now, path=self.path))
        life.record_event("breakfast_done", now=self.now, path=self.path)
        self.assertFalse(life.still_relevant(decision, ready=True, idle_seconds=900, now=self.now, path=self.path))

    def test_cancelled_reservation_can_retry_uncertain_cannot(self):
        first = self.reserve()
        life.finish_offer(first, "cancelled_before_send", path=self.path)
        retry = self.reserve()
        life.finish_offer(retry, "delivery_uncertain", path=self.path)
        self.assertIsNone(self.reserve(at(8, 50)))

    def test_disabled_and_emergency_do_not_create_storage(self):
        self.cfg["life_intelligence_enabled"] = False
        self.assertIsNone(self.reserve())
        self.assertFalse(self.path.exists())
        with self.assertRaises(PermissionError):
            life.record_event("busy", path=self.path)
        self.cfg["life_intelligence_enabled"] = True
        with patch("core.security_hub.is_emergency_stopped", return_value=True):
            self.assertIsNone(self.reserve())
            self.assertFalse(self.path.exists())
            with self.assertRaises(PermissionError):
                life.record_event("busy", path=self.path)

    def test_plugin_contract_and_registration(self):
        from plugins.ayat_life_context import PLUGIN, run
        self.assertEqual(PLUGIN["name"], "ayat_life_context")
        enum = PLUGIN["parameters"]["properties"]["event"]["enum"]
        self.assertEqual(set(enum), set(life.EVENTS))
        with patch.object(life, "STATE_DB", self.path):
            self.assertIn("saved", run({"action": "record", "event": "busy"}))
            self.assertIn("busy", run({"action": "status"}))
            self.assertIn("Unsupported", run({"action": "record", "event": "order_food"}))


class IntegrationTests(unittest.TestCase):
    def test_staged_food_servers_preserve_existing_and_block_commerce(self):
        from core import mcp_registry, life_food
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(mcp_registry, "REG_FILE", Path(folder) / "mcp.json"), \
             patch("core.security_hub.is_emergency_stopped", return_value=False), \
             patch.object(mcp_registry, "audit_event"):
            # Existing endpoint must not be overwritten by setup.
            mcp_registry.register_server("swiggy-food", "streamable-http", "https://mcp.swiggy.com/food", approved=True)
            result = life_food.stage_servers()
            self.assertTrue(result["ok"])
            self.assertEqual(set(result["added_unapproved"]), {"swiggy-instamart", "swiggy-dineout"})
            self.assertEqual(life_food.stage_servers()["added_unapproved"], [])
            entries = {srv["name"]: srv for srv in mcp_registry.list_servers()}
            self.assertTrue(entries["swiggy-food"]["approved"])
            self.assertFalse(entries["swiggy-instamart"]["enabled"])
            with patch.object(mcp_registry, "_remote_mcp_session", side_effect=AssertionError("must not call commerce")):
                blocked = mcp_registry.call_server_tool("swiggy-food", "place_order", {})
            self.assertFalse(blocked["ok"])
            self.assertIn("checkout", blocked["error"])

    def test_cached_weather_permission_city_and_expiry(self):
        from core import nearby_alerts
        import time
        rec = {"ok": True, "city": "Balasore", "rain_prob_pct": 70, "_observed": time.monotonic()}
        with patch.object(nearby_alerts, "_recent_weather", rec), \
             patch.object(nearby_alerts, "get_alerts_config", return_value={"city": "Balasore"}), \
             patch.object(nearby_alerts, "is_permitted", return_value=True):
            self.assertEqual(nearby_alerts.get_recent_city_weather()["rain_prob_pct"], 70)
            with patch.object(nearby_alerts, "is_permitted", return_value=False):
                self.assertIsNone(nearby_alerts.get_recent_city_weather())
            with patch.object(nearby_alerts, "get_alerts_config", return_value={"city": "Delhi"}):
                self.assertIsNone(nearby_alerts.get_recent_city_weather())
            self.assertIsNone(nearby_alerts.get_recent_city_weather(max_age_sec=-1))

    def test_live_host_dispatches_speech_only_and_blocks_tool(self):
        # Execute the exact methods extracted from main.py without importing its
        # Windows/audio/Gemini dependencies. This is a mocked runtime boundary.
        import time
        tree = ast.parse((BASE / "main.py").read_text(encoding="utf-8"))
        live = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "JarvisLive")
        methods = [n for n in live.body if isinstance(n, ast.AsyncFunctionDef) and n.name in
                   ("_routine_checkin", "_execute_tool")]
        ns = {"asyncio": asyncio, "time": time, "types": SimpleNamespace(FunctionResponse=lambda **kw: kw)}
        exec(compile(ast.Module(body=methods, type_ignores=[]), "<main methods>", "exec"), ns)
        session = SimpleNamespace(send_client_content=AsyncMock())
        owner = SimpleNamespace(session=session, ui=SimpleNamespace(muted=False, write_log=lambda _: None),
                                _routine_ready=lambda: True, _proactive=SimpleNamespace(mark_triggered=lambda: None),
                                _last_user_speech=time.monotonic()-1000, _routines=None)
        decision = decide(at(8))[0]
        with patch("core.voice_guard.get_personality_config", return_value=default_settings()), \
             patch("core.security_hub.is_emergency_stopped", return_value=False), \
             patch.object(life, "reserve_next", return_value=decision), \
             patch.object(life, "still_relevant", return_value=True), \
             patch.object(life, "finish_offer") as finish:
            asyncio.run(ns["_routine_checkin"](owner, {}))
            session.send_client_content.assert_awaited_once()
            self.assertIn("do not call any tool", str(session.send_client_content.call_args))
            finish.assert_called_once_with(decision, "submitted_to_live_session")
            response = asyncio.run(ns["_execute_tool"](owner, SimpleNamespace(name="call_tarik", id="test")))
            self.assertIn("Blocked", response["response"]["result"])


if __name__ == "__main__":
    unittest.main()
