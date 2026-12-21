"""
End-to-end scenario tests for AYAT (language routing, local awareness,
provider failover, emergency stop, memory persistence, and SQLite integrity).
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_scenario_provider_failover_preserves_response():
    from core import multi_brain as mb

    class _Resp:
        def __init__(self, code: int, txt: str = ""):
            self.status_code = code
            self._txt = txt
        def json(self):
            return {"choices": [{"message": {"content": self._txt}}]}

    class _FakeClient:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, **kw):
            if "deepseek" in url:
                return _Resp(500)
            return _Resp(200, "Assalamu Alaikum! Main madad ke liye tayyar hoon.")

    with (
        patch.object(mb, "select_provider_chain", return_value=["deepseek", "openrouter"]),
        patch.object(mb, "_next_key", return_value="k"),
        patch("httpx.Client", _FakeClient),
    ):
        res = mb.chat_with_fallback("hello", task_type="reasoning", use_cache=False)
    assert res["ok"] is True
    assert res["provider"] == "openrouter"
    assert "Assalamu Alaikum" in res["text"]


def test_scenario_emergency_stop_and_recovery():
    from core.activepieces_gateway import resolve_and_execute
    from core.nearby_alerts import AWARENESS_MONITOR
    from core.security_hub import is_emergency_stopped, reset_emergency_stop, trigger_emergency_stop

    trigger_emergency_stop("e2e_test")
    assert is_emergency_stopped() is True
    assert resolve_and_execute("web_search", {"query": "test"})["ok"] is False
    assert AWARENESS_MONITOR.sync_now(force=True)["ok"] is False

    reset_emergency_stop()
    assert is_emergency_stopped() is False


def test_scenario_sqlite_awareness_integrity():
    from core.nearby_alerts import AWARENESS_DB, _db_conn

    con = _db_conn()
    con.close()
    assert AWARENESS_DB.exists()
    c2 = sqlite3.connect(str(AWARENESS_DB), timeout=5.0)
    try:
        row = c2.execute("PRAGMA integrity_check").fetchone()
    finally:
        c2.close()
    assert row and row[0] == "ok"


def test_scenario_memory_roundtrip_non_destructive(tmp_path):
    from memory import memory_manager as mm

    tmp_mem = tmp_path / "long_term.json"
    with patch.object(mm, "MEMORY_PATH", tmp_mem):
        data = mm.load_memory()
        data.setdefault("preferences", {})["test_lang"] = {"value": "Hindi/Urdu", "ts": "2026-12-21"}
        mm.save_memory(data)
        reloaded = mm.load_memory()
    assert reloaded["preferences"]["test_lang"]["value"] == "Hindi/Urdu"
