"""
tools/test_api_hub.py — Verification suite for AYAT Worldwide API Discovery &
Integration Hub (FTS5 search, OpenAPI parser, SSRF guard, live GitHub discovery,
intelligent selection, caching, and fallback).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_seed_search_and_ssrf():
    from core.api_hub import _is_safe_public_url, parse_openapi_spec, search_apis, select_best_api

    assert _is_safe_public_url("https://api.open-meteo.com") is True
    assert _is_safe_public_url("http://api.open-meteo.com") is False
    assert _is_safe_public_url("https://127.0.0.1:8000") is False
    assert _is_safe_public_url("https://192.168.1.10/api") is False

    hits = search_apis("weather")
    assert len(hits) >= 1 and hits[0]["name"] == "Open-Meteo Weather"
    best = select_best_api("weather")
    assert len(best) >= 1 and best[0]["approved"] is True

    spec = parse_openapi_spec({
        "openapi": "3.0.3",
        "info": {"title": "Test API", "version": "2.1"},
        "servers": [{"url": "https://api.example.com"}],
        "paths": {"/items": {"get": {}}, "/health": {"get": {}}},
    })
    assert spec["ok"] is True and spec["title"] == "Test API" and spec["endpoints_count"] == 2
    bad_spec = parse_openapi_spec("http://127.0.0.1/openapi.json")
    assert bad_spec["ok"] is False
    print("PASS  API Hub seed, FTS5 search, OpenAPI parser & SSRF guard")


def test_live_github_discovery_and_cached_invoke():
    from core.api_hub import discover_github_apis, invoke_api_with_fallback
    from plugins import ayat_suite

    disc = discover_github_apis("public apis", limit=4)
    assert disc["ok"] is True and disc["seen"] >= 1, disc

    res1 = invoke_api_with_fallback("weather", path="/v1/forecast?latitude=22.57&longitude=88.36&current=temperature_2m")
    assert res1["ok"] is True and res1["cached"] is False, res1
    res2 = invoke_api_with_fallback("weather", path="/v1/forecast?latitude=22.57&longitude=88.36&current=temperature_2m")
    assert res2["ok"] is True and res2["cached"] is True, res2

    plug = json.loads(ayat_suite.run({"action": "search_apis", "query": "books"}))
    assert len(plug) >= 1
    print(f"PASS  Live GitHub discovery ({disc['seen']} repos) & cached API invocation ({res1['latency_ms']} ms)")


if __name__ == "__main__":
    test_seed_search_and_ssrf()
    test_live_github_discovery_and_cached_invoke()
    print("ALL_API_HUB_TESTS_PASSED")
