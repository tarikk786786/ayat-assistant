"""
tools/test_activepieces_gateway.py — Regression tests for Activepieces CE
Gateway, official MCP SDK availability, permission gates, and native fallback.
"""
from __future__ import annotations

import sys
import urllib.error
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_mcp_sdk_and_gateway_states() -> None:
    from core.activepieces_gateway import get_gateway_status
    from core.mcp_registry import sdk_available

    assert sdk_available() is True

    with patch("core.activepieces_gateway.load_api_keys", return_value={}):
        st = get_gateway_status()
        assert st["state"] == "NOT CONFIGURED" and st["ok"] is False

    err401 = urllib.error.HTTPError("https://ap.test", 401, "Unauthorized", {}, None)
    with patch("core.activepieces_gateway.load_api_keys", return_value={"activepieces_url": "https://ap.test", "activepieces_token": "bad"}), \
         patch("urllib.request.OpenerDirector.open", side_effect=err401):
        st_exp = get_gateway_status()
        assert st_exp["state"] == "EXPIRED" and st_exp["ok"] is False

    err429 = urllib.error.HTTPError("https://ap.test", 429, "Too Many Requests", {}, None)
    with patch("core.activepieces_gateway.load_api_keys", return_value={"activepieces_url": "https://ap.test"}), \
         patch("urllib.request.OpenerDirector.open", side_effect=err429):
        st_rl = get_gateway_status()
        assert st_rl["state"] == "RATE LIMITED"
    print("PASS  Official MCP SDK installed & honest Activepieces gateway states")


def test_gateway_permissions_dedup_and_compose() -> None:
    from core.activepieces_gateway import generate_activepieces_docker_compose, resolve_and_execute
    from core.security_hub import reset_emergency_stop

    reset_emergency_stop()
    denied = resolve_and_execute("send_email", {"to": "x@y.com"}, approved=False)
    assert denied["ok"] is False and denied["state"] == "PERMISSION DENIED"

    with patch("core.nearby_alerts.fetch_nearby_news_and_alerts", return_value={"ok": True, "city": "Balasore"}):
        r1 = resolve_and_execute("local_news", {"city": "Balasore"}, idempotency_key="news-test-1")
        assert r1["ok"] is True
        r2 = resolve_and_execute("local_news", {"city": "Balasore"}, idempotency_key="news-test-1")
        assert r2["ok"] is True and r2.get("deduplicated") is True

    comp = generate_activepieces_docker_compose()
    assert comp["ok"] is True and Path(comp["compose_path"]).exists()
    print("PASS  Gateway approval gate, deduplication, native fallback & CE compose")


if __name__ == "__main__":
    test_mcp_sdk_and_gateway_states()
    test_gateway_permissions_dedup_and_compose()
    print("ALL_ACTIVEPIECES_GATEWAY_TESTS_PASSED")
