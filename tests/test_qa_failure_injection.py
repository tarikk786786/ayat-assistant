"""
Failure-injection, concurrency, and recovery tests across AYAT subsystems.
"""
from __future__ import annotations

import concurrent.futures
import sys
from pathlib import Path
from unittest.mock import patch

import httpx

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_multibrain_malformed_json_and_429_failover():
    from core import multi_brain as mb

    class _BadResp:
        def __init__(self, status_code: int, bad_json: bool = False, text: str = ""):
            self.status_code = status_code
            self._bad = bad_json
            self._text = text

        def json(self):
            if self._bad:
                raise ValueError("malformed json")
            return {"choices": [{"message": {"content": self._text}}]}

    calls: list[str] = []

    class _FakeClient:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def post(self, url, **kw):
            calls.append(url)
            if "deepseek" in url:
                return _BadResp(429)
            if "openrouter" in url:
                return _BadResp(200, bad_json=True)
            return _BadResp(200, text="Fallback ok!")

    with (
        patch.object(mb, "select_provider_chain", return_value=["deepseek", "openrouter", "nvidia"]),
        patch.object(mb, "_next_key", return_value="test-key"),
        patch("httpx.Client", _FakeClient),
    ):
        res = mb.chat_with_fallback("hello test", task_type="reasoning", use_cache=False)
    assert res["ok"] is True
    assert res["provider"] == "nvidia"
    assert res["text"] == "Fallback ok!"
    assert len(calls) == 3


def test_multibrain_network_unavailable_bounded():
    from core import multi_brain as mb

    class _DownClient:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def post(self, url, **kw):
            raise httpx.ConnectError("Network unreachable")

    with (
        patch.object(mb, "select_provider_chain", return_value=["deepseek", "openrouter"]),
        patch.object(mb, "_next_key", return_value="test-key"),
        patch("httpx.Client", _DownClient),
    ):
        res = mb.chat_with_fallback("hello offline", task_type="reasoning", use_cache=False)
    assert res["ok"] is False
    assert "failed" in res["error"].lower()


def test_mcp_offline_and_missing_executable():
    from core import mcp_registry

    out = mcp_registry._stdio_rpc_session("nonexistent_mcp_binary_xyz123", [], timeout=2.0)
    assert out["ok"] is False
    assert "not found" in out["error"].lower()


def test_activepieces_and_rsshub_offline_degrade_cleanly():
    from core import activepieces_gateway as ap
    from core import nearby_alerts as na

    with (
        patch.object(ap, "load_api_keys", return_value={"activepieces_mcp_url": "http://127.0.0.1:59999/mcp"}),
        patch("core.mcp_registry.list_server_tools", return_value={"ok": False, "error": "Connection refused"}),
    ):
        st = ap.get_gateway_status()
    assert st["ok"] is False
    assert st["state"] == "DEGRADED"

    with (
        patch("memory.config_manager.load_api_keys", return_value={"rsshub_url": "http://127.0.0.1:59998"}),
        patch("core.discovery_engine.fetch_rss_feed", return_value={"ok": False, "error": "Connection refused", "entries": []}),
    ):
        rh = na.fetch_rsshub_route("/test/route")
    assert rh["ok"] is False


def test_concurrent_idempotency_single_execution():
    from core import activepieces_gateway as ap

    exec_count = {"n": 0}

    def fake_search(q, max_results=5):
        exec_count["n"] += 1
        return [{"title": f"item-{exec_count['n']}"}]

    key = f"concurrent-idem-{id(exec_count)}"
    with (
        patch("actions.web_search.search_results", side_effect=fake_search),
        patch.object(ap, "load_api_keys", return_value={}),
    ):
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            futs = [
                ex.submit(ap.resolve_and_execute, "web_search", {"query": "odisha"}, idempotency_key=key)
                for _ in range(6)
            ]
            results = [f.result() for f in futs]

    assert all(r["ok"] is True for r in results)
    assert exec_count["n"] == 1
