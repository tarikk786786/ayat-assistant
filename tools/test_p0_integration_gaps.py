"""
tools/test_p0_integration_gaps.py — Regression tests for the 4 P0 integration fixes:
1. MultiBrainLLM tool calling + multimodal prompt extraction + no _call_openai_compat ImportError
2. AccountsHub configured_unverified vs live verify_account_connection
3. Real JSON-RPC 2.0 STDIO MCP initialize -> tools/list -> tools/call execution
4. main.py MultiBrain fallback TTS speech synthesis wiring
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_multibrain_llm_tools_and_multimodal() -> None:
    from providers.llm_multibrain import MultiBrainLLM

    llm = MultiBrainLLM({"prefer_local": True})
    msgs = [{"role": "user", "content": [{"type": "text", "text": "check screen"}, {"type": "image", "data": "..."}]}]
    with patch("core.multi_brain.chat_with_fallback", return_value={
        "ok": True, "provider": "deepseek", "text": '{"tool_call": {"name": "screen_process", "args": {"target": "screen"}}}'
    }):
        txt, calls = llm.complete(msgs, tools=[{"name": "screen_process"}])
    assert txt == ""
    assert len(calls) == 1 and calls[0].name == "screen_process"
    print("PASS  MultiBrainLLM tool calling, multimodal & prefer_local")


def test_accounts_hub_no_fake_connected() -> None:
    from core.accounts_hub import get_account_statuses, verify_account_connection

    statuses = {s["id"]: s["status"] for s in get_account_statuses()}
    assert "connected" not in statuses.values(), f"Fake connected status found: {statuses}"
    v = verify_account_connection("unknown_xyz")
    assert v["ok"] is False
    print("PASS  AccountsHub reports configured_unverified (no fake connected)")


def test_real_stdio_mcp_execution() -> None:
    import core.mcp_registry as mcp

    server_code = """
import json, sys
for line in sys.stdin:
    msg = json.loads(line)
    mid = msg.get("id")
    m = msg.get("method")
    if m == "initialize":
        print(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{}}}}), flush=True)
    elif m == "tools/list":
        print(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"tools":[{"name":"ping","description":"Echo pong"}]}}), flush=True)
    elif m == "tools/call":
        print(json.dumps({"jsonrpc":"2.0","id":mid,"result":{"content":[{"type":"text","text":"pong"}]}}), flush=True)
"""
    orig_reg = mcp.REG_FILE
    try:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            srv_py = td_p / "dummy_mcp.py"
            srv_py.write_text(server_code, encoding="utf-8")
            mcp.REG_FILE = td_p / "mcp_reg.json"
            mcp.register_server("test_echo", "stdio", f'"{sys.executable}" "{srv_py}"', approved=True)

            listed = mcp.list_server_tools("test_echo")
            assert listed["ok"] is True and listed["tools"][0]["name"] == "ping"

            called = mcp.call_server_tool("test_echo", "ping", {})
            assert called["ok"] is True
            assert "pong" in called["wrapped"]
    finally:
        mcp.REG_FILE = orig_reg
    print("PASS  Real STDIO MCP initialize -> tools/list -> tools/call")


def test_main_fallback_tts_present() -> None:
    import threading
    from types import SimpleNamespace
    from unittest.mock import Mock
    from tests.test_voice_responsiveness import production_method

    command = production_method("_on_text_command", threading=threading)
    rt = SimpleNamespace(ui=Mock(), _wake_enabled=False, _loop=None, session=None,
                         _text_fallback_lock=threading.Lock())
    with patch("core.multi_brain.chat_with_fallback", return_value={"ok": True, "text": "Hello"}), \
         patch("core.tts.EdgeTTSEngine") as voice:
        voice.return_value.speak.side_effect = RuntimeError("no audio")
        command(rt, "Tell me a story")
        assert rt._text_fallback_lock.acquire(timeout=3)
        rt._text_fallback_lock.release()
        voice.return_value.speak.assert_called_once_with("Hello")
        rt.ui.write_log.assert_any_call("AYAT (multibrain): Hello")
        rt.ui.write_log.assert_any_call("SYS: Natural voice unavailable; reply shown as text.")
    assert "SAPI.SpVoice" not in (ROOT / "main.py").read_text(encoding="utf-8")
    print("PASS  main.py MultiBrain keeps text available on voice failure")


if __name__ == "__main__":
    test_multibrain_llm_tools_and_multimodal()
    test_accounts_hub_no_fake_connected()
    test_real_stdio_mcp_execution()
    test_main_fallback_tts_present()
    print("ALL_P0_INTEGRATION_GAP_TESTS_PASSED")
