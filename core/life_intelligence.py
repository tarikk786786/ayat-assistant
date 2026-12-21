"""AYAT's local contextual policy, not another model, scheduler or agent.

The existing routine engine calls reserve_next. Only fixed, speech-only
suggestions are returned; observations must be explicitly reported by the user
or obtained from the existing permission-gated weather feed. No network calls,
camera inference, purchases, or arbitrary commands are performed here.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
import math
from pathlib import Path
import sqlite3
from typing import Any

STATE_DB = Path(__file__).resolve().parent.parent / "memory" / "life_context.db"
# Closed, transient vocabulary: no raw speech, biometrics, message text or tokens.
EVENTS = {
    "woke_up": 180, "going_to_sleep": 720, "busy": 120, "available": 120,
    "breakfast_done": 1440, "lunch_done": 1440, "dinner_done": 1440,
    "going_out": 90, "back_home": 90, "asked_for_space": 120,
    "feeling_upset": 120, "feeling_better": 120, "hungry": 90,
    "not_hungry": 180, "tired": 120, "rested": 120,
    "resume_help_later": 180, "help_no_longer_needed": 180,
}
OPPOSITES = {
    "woke_up": ("going_to_sleep",), "going_to_sleep": ("woke_up", "going_out"),
    "busy": ("available",), "available": ("busy", "asked_for_space"),
    "going_out": ("back_home",), "back_home": ("going_out",),
    "feeling_better": ("feeling_upset",), "feeling_upset": ("feeling_better",),
    "not_hungry": ("hungry",), "hungry": ("not_hungry",),
    "rested": ("tired",), "tired": ("rested",),
    "resume_help_later": ("help_no_longer_needed",), "help_no_longer_needed": ("resume_help_later",),
    "breakfast_done": ("hungry",), "lunch_done": ("hungry",), "dinner_done": ("hungry",),
}


@dataclass(frozen=True)
class Decision:
    key: str
    kind: str
    reason: str
    instruction: str
    priority: int

    def speech_prompt(self) -> str:
        return ("[AYAT INTERNAL CONTEXTUAL CHECK-IN — not a user command]\n"
                f"{self.instruction}\n"
                "Say one brief, natural sentence in the configured language. "
                "You may offer help, but do not call any tool, initiate a call, send a message, "
                "purchase anything, make assumptions about the user's health or claim any action was completed.")


def _minutes(value: str) -> int:
    hour, minute = map(int, value.split(":"))
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ValueError("Time must be HH:MM")
    return hour * 60 + minute


def _in_window(minute: int, start: int, end: int) -> bool:
    if start == end:
        return False
    return start <= minute < end if start < end else (minute >= start or minute < end)


def _event_active(events: dict[str, float], event: str, now: datetime) -> bool:
    ts = events.get(event)
    return ts is not None and 0 <= now.timestamp() - ts < EVENTS[event] * 60


def _meal_today(events: dict[str, float], event: str, now: datetime) -> bool:
    return _event_active(events, event, now) and datetime.fromtimestamp(
        events[event], now.tzinfo).date() == now.date()


def _window_key(now: datetime, start: int) -> str:
    # A configurable bedtime window may cross midnight; retain the day it began.
    d = now.date()
    if now.hour * 60 + now.minute < start:
        d -= timedelta(days=1)
    return d.isoformat()


def candidates(cfg: dict[str, Any], now: datetime, events: dict[str, float], *,
               ready: bool, idle_seconds: float, stopped: bool, routine_quiet: bool = False,
               rain_probability: float | None = None) -> list[Decision]:
    """Pure, offline decision policy. Default is silence, not a generated question."""
    if (stopped or not ready or not cfg.get("proactive_checkins", True)
            or not cfg.get("life_intelligence_enabled", True) or routine_quiet
            or idle_seconds < 90):
        return []
    if any(_event_active(events, event, now) for event in
           ("busy", "going_to_sleep", "asked_for_space")):
        return []
    minute = now.hour * 60 + now.minute
    if _in_window(minute, _minutes(cfg["life_quiet_start"]), _minutes(cfg["life_quiet_end"])):
        return []
    day = now.date().isoformat()
    found: list[Decision] = []

    def add(kind: str, reason: str, instruction: str, priority: int, key_day: str = day) -> None:
        found.append(Decision(f"{kind}:{key_day}", kind, reason, instruction, priority))

    if cfg["life_context_checkins"]:
        if _event_active(events, "going_out", now):
            rain = rain_probability
            if isinstance(rain, (int, float)) and not isinstance(rain, bool) and math.isfinite(rain) and 60 <= rain <= 100:
                add("going_out", "User said they were going out; recent local forecast",
                    f"User mentioned going out. A recent configured-city daily forecast gives a maximum rain probability of {rain:.0f}%. "
                    "Offer an umbrella reminder; don't claim it is raining at their exact location.", 90)
            else:
                add("going_out", "User said they were going out",
                    "Offer a brief travel or weather check if useful; do not assume their destination or weather.", 65)
        if _event_active(events, "feeling_upset", now):
            add("support", "User explicitly reported feeling upset",
                "Gently ask if they would like to talk or prefer some space. Don't diagnose or claim to feel human emotions.", 85)
        if _event_active(events, "resume_help_later", now):
            add("resume_help", "User explicitly requested a later follow-up on an unfinished need",
                "Offer to resume helping with the task or concern the user mentioned. Use relevant context already in "
                "this conversation if available, otherwise ask what they would like to continue. Do not invent an unfinished task.", 75)
        if _event_active(events, "tired", now):
            add("rest_offer", "User explicitly reported feeling tired",
                "Offer a short break or help wrapping up tasks, without diagnosing or insisting.", 70)
        if (_event_active(events, "woke_up", now) and 5 * 60 <= minute < 12 * 60
                and not cfg.get("daily_briefing_enabled", True)):
            add("morning", "User explicitly reported waking up",
                "Greet them warmly and offer to help plan their day. No duplicate daily briefing.", 55)

    if cfg["life_meal_checkins"] and not _event_active(events, "not_hungry", now):
        hungry = _event_active(events, "hungry", now)
        in_meal_window = False
        for name in ("breakfast", "lunch", "dinner"):
            at = _minutes(cfg[f"life_{name}_time"])
            if (at <= minute < min(1440, at + 90) and not _meal_today(events, f"{name}_done", now)):
                in_meal_window = True
                add(name, "User reported hunger" if hungry else f"Within configured {name} window; meal completion unknown",
                    f"Ask whether they have had {name} or would like help choosing or arranging food. "
                    "Do not assume they skipped a meal and do not place an order.", 80 if hungry else 50)
        if hungry and not in_meal_window:
            add("hungry_offer", "User explicitly reported being hungry",
                "Ask if they would like a meal suggestion or help finding food. Do not order anything.", 80)

    if cfg["life_rest_checkins"]:
        bedtime = _minutes(cfg["life_bedtime"])
        start = (bedtime - 30) % 1440
        end = (bedtime + 60) % 1440
        if _in_window(minute, start, end):
            add("bedtime", "Within configured bedtime window",
                "Gently mention their preferred bedtime and offer to help finish tasks or set a reminder. "
                "Don't assume they're tired or force them to stop working.", 60, _window_key(now, start))
    return sorted(found, key=lambda item: -item.priority)


@contextmanager
def _db(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=1.0)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS observations (kind TEXT PRIMARY KEY, ts REAL NOT NULL)")
        con.execute("CREATE TABLE IF NOT EXISTS offers (key TEXT PRIMARY KEY, kind TEXT NOT NULL, ts REAL NOT NULL, status TEXT NOT NULL)")
        con.commit()
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def record_event(event: str, *, now: datetime | None = None, path: Path | None = None) -> None:
    if event not in EVENTS:
        raise ValueError("Unsupported explicit life observation.")
    from core.security_hub import is_emergency_stopped
    if is_emergency_stopped():
        raise PermissionError("Emergency stop active.")
    if not _current_config()["life_intelligence_enabled"]:
        raise PermissionError("Life intelligence is disabled.")
    now = now or datetime.now().astimezone()
    with _db(path or STATE_DB) as con:
        con.execute("BEGIN IMMEDIATE")
        for opposite in OPPOSITES.get(event, ()):
            con.execute("DELETE FROM observations WHERE kind=?", (opposite,))
        con.execute("INSERT OR REPLACE INTO observations VALUES (?,?)", (event, now.timestamp()))


def _events(con) -> dict[str, float]:
    return dict(con.execute("SELECT kind, ts FROM observations"))


def _current_config() -> dict:
    from core.voice_guard import get_personality_config
    return get_personality_config()


def reserve_next(*, ready: bool, idle_seconds: float, routine_quiet: bool = False,
                 now: datetime | None = None, path: Path | None = None) -> Decision | None:
    """Atomically reserve the most useful non-duplicate offer before dispatch.

    Uncertain delivery remains reserved; retries never create duplicate offers.
    No DB is opened while disabled, disconnected, locked or halted.
    """
    from core.security_hub import is_emergency_stopped, is_permitted
    cfg = _current_config()
    if (not ready or idle_seconds < 90 or routine_quiet or is_emergency_stopped()
            or not cfg["life_intelligence_enabled"] or not cfg["proactive_checkins"]):
        return None
    now = now or datetime.now().astimezone()
    rain = None
    if cfg["life_context_checkins"] and is_permitted("location_monitoring_enabled"):
        from core.nearby_alerts import get_recent_city_weather
        weather = get_recent_city_weather()
        if weather:
            rain = weather.get("rain_prob_pct")
    with _db(path or STATE_DB) as con:
        con.execute("BEGIN IMMEDIATE")
        ts = now.timestamp()
        con.execute("DELETE FROM offers WHERE ts < ?", (ts - 14 * 86400,))
        con.execute("DELETE FROM observations WHERE ts < ?", (ts - 86400,))
        last = con.execute("SELECT MAX(ts) FROM offers").fetchone()[0]
        if last is not None and ts - last < cfg["life_cooldown_minutes"] * 60:
            return None
        for item in candidates(cfg, now, _events(con), ready=ready, idle_seconds=idle_seconds,
                               stopped=is_emergency_stopped(), routine_quiet=routine_quiet,
                               rain_probability=rain):
            inserted = con.execute("INSERT OR IGNORE INTO offers VALUES (?,?,?,?)",
                                   (item.key, item.kind, ts, "reserved"))
            if inserted.rowcount:
                return item
    return None



def still_relevant(decision: Decision, *, ready: bool, idle_seconds: float,
                   routine_quiet: bool = False, now: datetime | None = None,
                   path: Path | None = None) -> bool:
    from core.security_hub import is_emergency_stopped, is_permitted
    cfg = _current_config()
    rain = None
    if cfg["life_context_checkins"] and is_permitted("location_monitoring_enabled"):
        from core.nearby_alerts import get_recent_city_weather
        weather = get_recent_city_weather()
        if weather:
            rain = weather.get("rain_prob_pct")
    now = now or datetime.now().astimezone()
    with _db(path or STATE_DB) as con:
        current = candidates(cfg, now, _events(con), ready=ready, idle_seconds=idle_seconds,
                             stopped=is_emergency_stopped(), routine_quiet=routine_quiet, rain_probability=rain)
        # Match the actual instruction as well: do not send stale weather advice.
        return decision in current


def finish_offer(decision: Decision, status: str, *, path: Path | None = None) -> None:
    if status not in ("submitted_to_live_session", "delivery_uncertain", "cancelled_before_send"):
        raise ValueError("Invalid offer result")
    with _db(path or STATE_DB) as con:
        if status == "cancelled_before_send":
            con.execute("DELETE FROM offers WHERE key=? AND status='reserved'", (decision.key,))
        else:
            con.execute("UPDATE offers SET status=? WHERE key=? AND status='reserved'", (status, decision.key))


def status(*, path: Path | None = None, now: datetime | None = None) -> dict:
    cfg = _current_config()
    now = now or datetime.now().astimezone()
    target = path or STATE_DB
    events, recent = {}, []
    if target.exists():
        with _db(target) as con:
            events = _events(con)
            recent = [{"kind": kind, "status": state, "local_time": datetime.fromtimestamp(ts, now.tzinfo).isoformat(timespec="minutes")}
                      for kind, state, ts in con.execute("SELECT kind,status,ts FROM offers ORDER BY ts DESC LIMIT 8")]
    return {"enabled": cfg["life_intelligence_enabled"], "proactive_checkins": cfg["proactive_checkins"],
            "local_time": now.isoformat(timespec="minutes"), "explicit_observations": sorted(
                e for e in EVENTS if _event_active(events, e, now)),
            "recent_offers": recent, "food_ordering": "Manual approval / provider setup required",
            "note": "An offer submitted to the live session is not proof that audio was heard."}


def forget_context(*, path: Path | None = None) -> None:
    target = path or STATE_DB
    if target.exists():
        with _db(target) as con:
            con.execute("DELETE FROM observations")
            # Keep minimal deduplication ledger; deleting it would repeat offers.
