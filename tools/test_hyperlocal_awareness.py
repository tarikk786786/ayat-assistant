"""
tools/test_hyperlocal_awareness.py — Regression & live tests for hyperlocal
awareness, SQLite deduplication, RSSHub fallback, and AWARENESS_MONITOR.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_sqlite_dedup_and_rsshub_fallback() -> None:
    import core.nearby_alerts as na

    orig_db = na.AWARENESS_DB
    try:
        with tempfile.TemporaryDirectory() as td:
            na.AWARENESS_DB = Path(td) / "awareness.db"
            items = [{"tier": "local", "category": "news", "title": "Balasore heavy rain alert", "url": "https://ex.in/1", "source": "IMD", "urgency": 2}]
            u1 = na._store_awareness_items(items)
            u2 = na._store_awareness_items(items)  # duplicate must be suppressed
            assert len(u1) == 1 and len(u2) == 0
            stored = na.list_awareness_items(unread_only=True)
            assert len(stored) == 1 and stored[0]["title"] == "Balasore heavy rain alert"
            mr = na.mark_all_awareness_read()
            assert mr["ok"] is True and mr["marked_read"] == 1
            assert len(na.list_awareness_items(unread_only=True)) == 0

            # RSSHub fallback when unconfigured or offline
            with patch("memory.config_manager.load_api_keys", return_value={}):
                rh = na.fetch_rsshub_route("/telegram/channel/test")
                assert rh["ok"] is False and rh["state"] == "NOT CONFIGURED"
    finally:
        na.AWARENESS_DB = orig_db
    print("PASS  SQLite hyperlocal deduplication, read tracking & RSSHub fallback")


def test_awareness_monitor_lifecycle() -> None:
    from core.nearby_alerts import AWARENESS_MONITOR

    assert AWARENESS_MONITOR.start(interval_sec=300)["ok"] is True
    assert AWARENESS_MONITOR.pause()["paused"] is True
    assert AWARENESS_MONITOR.resume()["paused"] is False
    st = AWARENESS_MONITOR.status()
    assert st["running"] is True
    assert AWARENESS_MONITOR.stop()["running"] is False
    print("PASS  AWARENESS_MONITOR start/pause/resume/stop lifecycle")


def test_live_balasore_and_youtube_rss() -> None:
    from core.nearby_alerts import fetch_nearby_news_and_alerts

    res = fetch_nearby_news_and_alerts(city="Balasore", limit=4)
    assert res["ok"] is True and res["city"] == "Balasore"
    assert len(res["headlines"]) >= 1
    assert len(res["youtube"]) >= 1
    print(f"PASS  Live Balasore news ({len(res['headlines'])}) & YouTube RSS ({len(res['youtube'])})")


if __name__ == "__main__":
    test_sqlite_dedup_and_rsshub_fallback()
    test_awareness_monitor_lifecycle()
    test_live_balasore_and_youtube_rss()
    print("ALL_HYPERLOCAL_AWARENESS_TESTS_PASSED")
