"""Unified versioned internal event bus for native AYAT (ayat.event.v1).

Provides a single bounded, thread-safe, event-driven stream connecting backend
actions to the Quantum Reactor, voice visualization, Communications, Task monitor,
Live Workbench, and System Diagnostics — zero polling bloat, zero secret leaks.
"""
from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from typing import Any

from core.api_key_health import redact_error

EVENT_SCHEMA = "ayat.event.v1"

EVENT_STATES = frozenset({
    "REQUEST_RECEIVED",
    "LISTENING",
    "UNDERSTANDING",
    "THINKING",
    "RESEARCHING",
    "PLANNING",
    "EXECUTING",
    "AWAITING_APPROVAL",
    "PROGRESS_UPDATED",
    "SPEAKING",
    "INTERRUPTED",
    "COMPLETED",
    "FAILED",
    "RECOVERING",
    "DISCONNECTED",
})

FILTER_CATEGORIES = (
    "All",
    "Live",
    "Past",
    "Upcoming",
    "Trending",
    "Updates",
    "Required",
    "Automations",
    "Logs",
    "Errors",
)

_LIVE_STATES = {"REQUEST_RECEIVED", "LISTENING", "UNDERSTANDING", "THINKING", "RESEARCHING", "PLANNING", "EXECUTING", "PROGRESS_UPDATED", "SPEAKING", "RECOVERING"}
_PAST_STATES = {"COMPLETED", "INTERRUPTED", "DISCONNECTED"}
_ERROR_STATES = {"FAILED", "DISCONNECTED"}


class AyatEventBus:
    """Bounded thread-safe pub/sub event bus with category filtering."""

    def __init__(self, max_events: int = 256):
        self._max = max(16, int(max_events))
        self._lock = threading.RLock()
        self._events: deque[dict[str, Any]] = deque(maxlen=self._max)
        self._listeners: list[Callable[[dict[str, Any]], None]] = []
        self._seq = 0

    def subscribe(self, fn: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        with self._lock:
            self._listeners.append(fn)

        def _unsub() -> None:
            with self._lock:
                try:
                    self._listeners.remove(fn)
                except ValueError:
                    pass

        return _unsub

    def emit(
        self,
        state: str,
        *,
        source: str = "controller",
        category: str | None = None,
        message: str = "",
        request_id: str | None = None,
        session_id: str | None = None,
        task_id: str | None = None,
        error: str | None = None,
        cancelable: bool = False,
        progress: float | None = None,
    ) -> dict[str, Any]:
        st = str(state or "").upper()
        if st not in EVENT_STATES:
            raise ValueError(f"Unsupported event state: {state!r}")
        cat = category if category in FILTER_CATEGORIES and category != "All" else (
            "Errors" if st in _ERROR_STATES else
            "Required" if st == "AWAITING_APPROVAL" else
            "Live" if st in _LIVE_STATES else
            "Past" if st in _PAST_STATES else "Logs"
        )
        evt: dict[str, Any] = {
            "schema": EVENT_SCHEMA,
            "event_id": uuid.uuid4().hex[:12],
            "seq": 0,
            "ts": round(time.time(), 3),
            "state": st,
            "category": cat,
            "source": str(source)[:64],
            "message": redact_error(message),
            "request_id": str(request_id or ""),
            "session_id": str(session_id or ""),
            "task_id": str(task_id or ""),
            "error": redact_error(error) if error else None,
            "cancelable": bool(cancelable),
            "progress": round(max(0.0, min(1.0, float(progress))), 3) if isinstance(progress, (int, float)) else None,
        }
        with self._lock:
            self._seq += 1
            evt["seq"] = self._seq
            self._events.append(evt)
            listeners = list(self._listeners)
        for fn in listeners:
            try:
                fn(evt)
            except Exception:
                pass
        return evt

    def query(self, filter_name: str = "All", *, limit: int = 100) -> list[dict[str, Any]]:
        name = filter_name if filter_name in FILTER_CATEGORIES else "All"
        cap = max(1, min(self._max, int(limit)))
        with self._lock:
            items = list(self._events)
        if name == "All":
            return items[-cap:]
        if name == "Live":
            return [e for e in items if e["state"] in _LIVE_STATES or e["category"] == "Live"][-cap:]
        if name == "Past":
            return [e for e in items if e["state"] in _PAST_STATES or e["category"] == "Past"][-cap:]
        if name == "Errors":
            return [e for e in items if e["state"] in _ERROR_STATES or e["error"] or e["category"] == "Errors"][-cap:]
        if name == "Required":
            return [e for e in items if e["state"] == "AWAITING_APPROVAL" or e["category"] == "Required"][-cap:]
        return [e for e in items if e["category"] == name][-cap:]

    def clear(self) -> None:
        with self._lock:
            self._events.clear()

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {"schema": EVENT_SCHEMA, "seq": self._seq, "buffered": len(self._events), "max_events": self._max, "listeners": len(self._listeners)}


EVENT_BUS = AyatEventBus()
