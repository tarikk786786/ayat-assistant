"""
1,512 contextual scenario verification matrix for AYAT Life Intelligence.
Covers 24 hours, event combinations, opposites, quiet/opt-out flags, weather/rain,
and autonomy boundaries — never modifies production memory/life_context.db.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_500_plus_contextual_scenarios():
    from core import life_intelligence as li
    from core.settings_service import default_settings

    cfg_base = default_settings()
    cfg_base["proactive_checkins"] = True
    cfg_base["life_intelligence_enabled"] = True

    events_pool = [
        (),
        ("woke_up",),
        ("going_to_sleep",),
        ("busy",),
        ("asked_for_space",),
        ("available",),
        ("breakfast_done",),
        ("lunch_done",),
        ("dinner_done",),
        ("going_out",),
        ("back_home",),
        ("hungry",),
        ("not_hungry",),
        ("tired",),
        ("feeling_upset",),
        ("feeling_better",),
        ("going_out", "busy"),
        ("hungry", "asked_for_space"),
        ("woke_up", "breakfast_done"),
        ("going_to_sleep", "tired"),
        ("feeling_upset", "asked_for_space"),
    ]

    rain_probs = [0.0, 30.0, 80.0]
    checked = 0
    for hour in range(24):
        now = datetime(2026, 12, 22, hour, 15, 0)
        for evs in events_pool:
            for rain in rain_probs:
                ev_map = {e: (now - timedelta(minutes=5)).timestamp() for e in evs}
                cands = li.candidates(
                    cfg_base,
                    now,
                    ev_map,
                    ready=True,
                    idle_seconds=120.0,
                    stopped=False,
                    rain_probability=rain,
                )
                assert isinstance(cands, list)
                for c in cands:
                    assert isinstance(c, li.Decision)
                    prompt = c.speech_prompt()
                    assert "do not call any tool" in prompt.lower()
                if any(q in evs for q in ("busy", "going_to_sleep", "asked_for_space")):
                    assert len(cands) == 0, f"Unexpected offer during quiet state at {hour}:00 ({evs})"
                checked += 1

    # 24 * 21 * 3 = 1,512 distinct contextual scenarios verified!
    assert checked >= 500


def test_life_opposites_and_forget_isolated(tmp_path):
    from core import life_intelligence as li

    db = tmp_path / "life_context.db"
    now = datetime(2026, 12, 22, 10, 0, 0)
    li.record_event("busy", now=now, path=db)
    assert "busy" in li.status(path=db, now=now)["explicit_observations"]
    li.record_event("available", now=now + timedelta(seconds=10), path=db)
    st = li.status(path=db, now=now + timedelta(seconds=10))
    assert "busy" not in st["explicit_observations"]
    assert "available" in st["explicit_observations"]

    li.forget_context(path=db)
    assert li.status(path=db, now=now + timedelta(seconds=20))["explicit_observations"] == []


def test_swiggy_mcp_stage_never_auto_orders():
    from core import life_food

    st = life_food.setup_status()
    assert "Manual website checkout only" in st["ordering"]
    assert set(st["providers"].keys()) == {"swiggy-food", "swiggy-instamart", "swiggy-dineout"}
