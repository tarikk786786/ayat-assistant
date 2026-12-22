"""
Regression tests for all 7+ confirmed P0 repository failures and production readiness fixes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_fix1_multibrain_preferred_and_vision_contract():
    from providers.llm_multibrain import MultiBrainLLM

    llm = MultiBrainLLM({"prefer_local": True})
    seen: dict = {}

    def fake_chat(prompt, task_type="reasoning", timeout=20.0, **kwargs):
        seen["prompt"] = prompt
        seen["task_type"] = task_type
        seen["preferred"] = kwargs.get("preferred")
        seen["images"] = kwargs.get("images")
        return {"ok": True, "text": "Namaste Jaan!", "provider": "ollama"}

    with patch("core.multi_brain.chat_with_fallback", side_effect=fake_chat):
        text, calls = llm.complete(
            [{"role": "user", "content": [{"type": "text", "text": "describe"}, {"type": "image_url", "image_url": {"url": "https://example.com/a.jpg"}}]}]
        )
    assert text == "Namaste Jaan!"
    assert calls == []
    assert seen["preferred"] == "ollama"
    assert seen["task_type"] == "vision"
    assert len(seen["images"]) == 1


def test_fix2_activepieces_emergency_stop():
    from core import activepieces_gateway as ap
    from core.security_hub import reset_emergency_stop, trigger_emergency_stop

    trigger_emergency_stop("test_fix2")
    try:
        r1 = ap.discover_activepieces_tools()
        r2 = ap.resolve_and_execute("local_news", {"city": "Balasore"})
        assert r1["ok"] is False and r1["state"] == "PERMISSION DENIED"
        assert r2["ok"] is False and r2["state"] == "PERMISSION DENIED"
    finally:
        reset_emergency_stop()


def test_fix3_awareness_monitor_emergency_stop():
    from core.nearby_alerts import AWARENESS_MONITOR
    from core.security_hub import reset_emergency_stop, trigger_emergency_stop

    trigger_emergency_stop("test_fix3")
    try:
        res = AWARENESS_MONITOR.sync_now(force=True)
        assert res["ok"] is False
        assert "Emergency stop" in res["error"]
        assert AWARENESS_MONITOR.status()["running"] is False
    finally:
        reset_emergency_stop()


def test_fix4_mcp_is_error_propagates():
    from core import mcp_registry

    fake_srv = [{"name": "mock_stdio", "transport": "stdio", "endpoint": "python -V", "enabled": True, "approved": True}]
    fake_rpc = {"ok": True, "responses": [{"id": 3, "result": {"isError": True, "content": [{"type": "text", "text": "boom"}]}}]}
    with (
        patch.object(mcp_registry, "list_servers", return_value=fake_srv),
        patch.object(mcp_registry, "_stdio_rpc_session", return_value=fake_rpc),
    ):
        out = mcp_registry.call_server_tool("mock_stdio", "bad_tool", {})
    assert out["ok"] is False
    assert "boom" in out["error"]


def test_fix5_multibrain_rejects_unapproved_tool_and_bad_schema():
    from providers.llm_multibrain import MultiBrainLLM

    llm = MultiBrainLLM({})
    tools = [{"name": "allowed_tool", "parameters": {"type": "object", "required": ["city"]}}]

    with patch("core.multi_brain.chat_with_fallback", return_value={"ok": True, "text": json.dumps({"tool_call": {"name": "evil_shell", "args": {"cmd": "rm -rf"}}})}):
        txt, calls = llm.complete([{"role": "user", "content": "run allowed_tool"}], tools=tools)
    assert calls == []
    assert "Rejected unauthorized tool" in txt

    with patch("core.multi_brain.chat_with_fallback", return_value={"ok": True, "text": json.dumps({"tool_call": {"name": "allowed_tool", "args": {}}})}):
        txt2, calls2 = llm.complete([{"role": "user", "content": "run allowed_tool"}], tools=tools)
    assert calls2 == []
    assert "missing required fields" in txt2

    with patch("core.multi_brain.chat_with_fallback", return_value={"ok": True, "text": json.dumps({"tool_call": {"name": "allowed_tool", "args": {"city": "Balasore"}}})}):
        txt3, calls3 = llm.complete([{"role": "user", "content": "run allowed_tool"}], tools=tools)
    assert txt3 == ""
    assert len(calls3) == 1 and calls3[0].name == "allowed_tool"


def test_fix6_activepieces_http200_alone_not_verified():
    from core import activepieces_gateway as ap

    class _FakeResp:
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class _FakeOpener:
        def open(self, req, timeout=4.0): return _FakeResp()

    with (
        patch.object(ap, "load_api_keys", return_value={"activepieces_url": "http://127.0.0.1:8080"}),
        patch("urllib.request.build_opener", return_value=_FakeOpener()),
    ):
        st = ap.get_gateway_status()
    assert st["ok"] is False
    assert st["state"] != "VERIFIED CONNECTED"


def test_fix7_idempotency_returns_cached_result():
    from core import activepieces_gateway as ap

    calls = {"n": 0}

    def fake_search(q, max_results=5):
        calls["n"] += 1
        return [{"title": f"res-{calls['n']}", "query": q}]

    with (
        patch("actions.web_search.search_results", side_effect=fake_search),
        patch.object(ap, "load_api_keys", return_value={}),
    ):
        key = f"idem-test-{id(calls)}"
        r1 = ap.resolve_and_execute("web_search", {"query": "balasore"}, idempotency_key=key)
        r2 = ap.resolve_and_execute("web_search", {"query": "balasore"}, idempotency_key=key)
    assert r1["ok"] is True
    assert r2["ok"] is True and r2.get("deduplicated") is True
    assert r2.get("cached_result") == r1
    assert calls["n"] == 1
