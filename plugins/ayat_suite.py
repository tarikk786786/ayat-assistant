"""
plugins/ayat_suite.py — Voice-accessible AYAT Suite tool bridging the existing
Mark-LVIII brain to AYAT's Knowledge Library, Discovery, Nearby Alerts, Media
Concierge, Security/Backup, Diagnostics, and OODA Self-Improvement modules.
"""
from __future__ import annotations

import json

PLUGIN = {
    "name": "ayat_suite",
    "description": (
        "Unified AYAT capability tool for: "
        "'search_library' (local imported docs/books), "
        "'discover_books' (OpenLibrary & Project Gutenberg), "
        "'import_doc' (import PDF/EPUB/DOCX/TXT/MD/CSV/JSON path), "
        "'weather_alerts' (selected-city weather & alerts), "
        "'nearby_news' (show nearby weather, local news RSS, YouTube & Instagram discovery in HUD News panel), "
        "'search_movies' (movie/streaming lookup), "
        "'github_discover' (GitHub repository discovery), "
        "'diagnostics' (RAM/CPU/disk/brain integrity), "
        "'backup_now' (create verified backup), "
        "'emergency_stop' (disable mic/camera immediately), "
        "'ooda_check' (run OODA self-improvement check), "
        "'start_call' / 'hangup_call' / 'call_history' / 'notify_by_call' (two-way calling & call notifications), "
        "'social_monitor' (public Mastodon hashtag trends), "
        "'list_mcp' (registered MCP servers), "
        "'analyze_data' (numeric stats/anomalies/forecast or CSV path), "
        "'forget_memory' (selective memory deletion by key), "
        "'record_feedback' (save user feedback for adaptive learning), "
        "'discover_apis' (discover public APIs on GitHub), "
        "'search_apis' (search local FTS5 API registry), "
        "'sync_apis' (24h API Hub sync), "
        "'brain_status' (multi-provider AI Brain availability & latency), "
        "'brain_discover' (discover models for provider id), "
        "'brain_chat' (task-routed multi-provider query with fallback), "
        "'discover_upgrades' (safe open-source & model discovery sweep), "
        "'activepieces_status' / 'activepieces_discover' / 'activepieces_run' (Activepieces CE gateway), "
        "'mcp_tools' / 'mcp_call' (execute approved MCP server tools), "
        "'github_tool' / 'vercel_tool' (authorized repo/project listing)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "One of: search_library, discover_books, import_doc, weather_alerts, "
                    "nearby_news, search_movies, github_discover, diagnostics, backup_now, "
                    "emergency_stop, ooda_check, start_call, hangup_call, call_history, notify_by_call, "
                    "social_monitor, list_mcp, analyze_data, forget_memory, record_feedback, "
                    "discover_apis, search_apis, sync_apis, brain_status, brain_discover, "
                    "brain_chat, discover_upgrades, activepieces_status, activepieces_discover, "
                    "activepieces_run, mcp_tools, mcp_call, github_tool, vercel_tool"
                ),
            },
            "query": {
                "type": "STRING",
                "description": "Search query, city name, movie title, or file path.",
            },
        },
        "required": ["action"],
    },
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    action = str((parameters or {}).get("action") or "").strip().lower()
    query = str((parameters or {}).get("query") or "").strip()

    try:
        if action == "search_library":
            from core.knowledge_library import search_library
            hits = search_library(query)
            if not hits:
                return f"No local library matches found for '{query}'."
            return json.dumps(hits[:5], ensure_ascii=False)

        if action == "discover_books":
            from core.knowledge_library import discover_books
            res = discover_books(query)
            return json.dumps(res.get("results", [])[:5], ensure_ascii=False)

        if action == "import_doc":
            from core.knowledge_library import import_document
            res = import_document(query)
            return json.dumps(res, ensure_ascii=False)

        if action == "weather_alerts":
            from core.nearby_alerts import fetch_city_weather
            res = fetch_city_weather(query or None)
            return json.dumps(res, ensure_ascii=False)

        if action == "nearby_news":
            from core.nearby_alerts import fetch_nearby_news_and_alerts
            res = fetch_nearby_news_and_alerts(query or None)
            if player is not None and res.get("digest"):
                player.show_content(f"NEWS — {res.get('city', 'Nearby')} Alerts", res["digest"])
                player.write_log(f"SYS: Nearby news & alerts loaded for {res.get('city')}.")
            return res.get("digest", json.dumps(res, ensure_ascii=False))[:1200]

        if action == "search_movies":
            from core.media_concierge import search_movies
            res = search_movies(query)
            return json.dumps(res, ensure_ascii=False)

        if action == "github_discover":
            from core.discovery_engine import search_github_repos
            res = search_github_repos(query)
            return json.dumps(res.get("repos", [])[:5], ensure_ascii=False)

        if action == "diagnostics":
            from core.system_diagnostics import full_diagnostics
            res = full_diagnostics()
            return json.dumps({
                "resources": res["resources"],
                "brain_intact": res["brain_integrity"].get("ok"),
            }, ensure_ascii=False)

        if action == "backup_now":
            from core.backup_manager import create_backup
            res = create_backup(label="voice")
            return json.dumps(res, ensure_ascii=False)

        if action == "emergency_stop":
            from core.security_hub import trigger_emergency_stop
            trigger_emergency_stop("Voice command emergency stop")
            if player is not None:
                player.write_log("SYS: Emergency stop activated — mic & camera disabled.")
            return "Emergency stop activated. Microphone and camera access is blocked until emergency stop is reset."

        if action == "ooda_check":
            from core.ooda_improver import run_ooda_cycle
            res = run_ooda_cycle(apply_model_upgrade=True)
            return json.dumps(res, ensure_ascii=False)

        if action == "start_call":
            from core.call_manager import CALL_MANAGER
            return json.dumps(CALL_MANAGER.start_call(direction="outgoing", reason=query or "AYAT calling"), ensure_ascii=False)

        if action == "notify_by_call":
            from core.call_manager import notify_by_call
            return json.dumps(notify_by_call("verified_alerts", query or "Important AYAT notification"), ensure_ascii=False)

        if action == "hangup_call":
            from core.call_manager import CALL_MANAGER
            return json.dumps(CALL_MANAGER.hang_up(), ensure_ascii=False)

        if action == "call_history":
            from core.call_manager import list_history
            return json.dumps(list_history()[:10], ensure_ascii=False)

        if action == "social_monitor":
            from core.social_intelligence import fetch_mastodon_tag
            return json.dumps(fetch_mastodon_tag(query or "ai"), ensure_ascii=False)[:1200]

        if action == "list_mcp":
            from core.mcp_registry import list_servers, sdk_available
            return json.dumps({"sdk_installed": sdk_available(), "servers": list_servers()}, ensure_ascii=False)

        if action == "mcp_tools":
            from core.mcp_registry import list_server_tools
            return json.dumps(list_server_tools(query or "activepieces"), ensure_ascii=False)[:1500]

        if action == "mcp_call":
            from core.mcp_registry import call_server_tool
            parts = (query or "").split("|", 2)
            srv, tname = (parts[0].strip(), parts[1].strip()) if len(parts) >= 2 else ("activepieces", query.strip())
            targs = json.loads(parts[2]) if len(parts) >= 3 and parts[2].strip().startswith("{") else {}
            from core import confirm
            from core.mcp_registry import list_servers
            entry = next((dict(x) for x in list_servers() if x.get("name") == srv), None)
            if not entry or not entry.get("approved") or not entry.get("enabled"):
                return "MCP server unavailable or unapproved."
            details = json.dumps(targs, ensure_ascii=False)
            if len(details) > 2000:
                return "MCP arguments too long for safe confirmation; split the request."
            def approved_call():
                current = next((x for x in list_servers() if x.get("name") == srv), None)
                if current != entry:
                    return "MCP configuration changed; request confirmation again."
                result = call_server_tool(srv, tname, targs)
                if player is not None:
                    player.show_content("MCP result", json.dumps(result, ensure_ascii=False)[:4000])
                return "MCP tool completed." if result.get("ok") else "MCP tool failed."
            return confirm.request("mcp_call", f"Run MCP tool {srv}/{tname}", details, approved_call)

        if action == "activepieces_status":
            from core.activepieces_gateway import get_gateway_status
            return json.dumps(get_gateway_status(), ensure_ascii=False)

        if action == "activepieces_discover":
            from core.activepieces_gateway import discover_activepieces_tools
            return json.dumps(discover_activepieces_tools(), ensure_ascii=False)[:1500]

        if action == "activepieces_run":
            from core.activepieces_gateway import resolve_and_execute
            parts = (query or "").split("|", 1)
            cap = parts[0].strip()
            p_args = json.loads(parts[1]) if len(parts) > 1 and parts[1].strip().startswith("{") else {"query": parts[1] if len(parts) > 1 else ""}
            from core import confirm
            from memory.config_manager import load_api_keys
            # Existing native read-only operations can execute without an extra click.
            cfg = load_api_keys()
            safe_native = {"local_news", "nearby_news", "weather", "web_search", "research",
                           "github_discover", "discover_apis"}
            if cap in safe_native and not cfg.get("activepieces_mcp_url"):
                return json.dumps(resolve_and_execute(cap, p_args), ensure_ascii=False)[:1500]
            details = json.dumps(p_args, ensure_ascii=False)
            if len(details) > 2000:
                return "Gateway arguments too long for safe confirmation; split the request."
            endpoint = cfg.get("activepieces_mcp_url")
            def approved_gateway():
                if load_api_keys().get("activepieces_mcp_url") != endpoint:
                    return "Gateway configuration changed; request confirmation again."
                result = resolve_and_execute(cap, p_args, approved=True)
                if player is not None:
                    player.show_content("Gateway result", json.dumps(result, ensure_ascii=False)[:4000])
                return "Gateway action completed." if result.get("ok") else "Gateway action failed."
            return confirm.request("gateway_call", f"Run gateway action {cap}", details, approved_gateway)

        if action == "analyze_data":
            from core.data_analytics import analyze_csv_file, analyze_numbers
            if query.endswith(".csv"):
                return json.dumps(analyze_csv_file(query), ensure_ascii=False)
            nums = [float(x.strip()) for x in query.split(",") if x.strip()]
            return json.dumps(analyze_numbers(nums), ensure_ascii=False)

        if action == "forget_memory":
            from memory.memory_manager import load_memory, save_memory
            mem = load_memory()
            removed = 0
            for cat in list(mem.keys()):
                if isinstance(mem[cat], dict) and query in mem[cat]:
                    mem[cat].pop(query, None)
                    removed += 1
            save_memory(mem)
            return json.dumps({"ok": True, "removed": removed, "key": query})

        if action == "record_feedback":
            from memory.memory_manager import update_memory
            import time as _t
            update_memory({"feedback": {f"fb_{int(_t.time())}": {"value": query}}})
            return json.dumps({"ok": True, "saved_feedback": query})

        if action == "discover_apis":
            from core.api_hub import discover_github_apis
            return json.dumps(discover_github_apis(query or "public apis openapi"), ensure_ascii=False)[:1200]

        if action == "search_apis":
            from core.api_hub import search_apis
            return json.dumps(search_apis(query), ensure_ascii=False)[:1200]

        if action == "sync_apis":
            from core.api_hub import sync_worldwide_apis
            return json.dumps(sync_worldwide_apis(force=True), ensure_ascii=False)[:1200]

        if action == "brain_status":
            from core.multi_brain import get_brain_dashboard
            return json.dumps(get_brain_dashboard(), ensure_ascii=False)

        if action == "brain_discover":
            from core.multi_brain import discover_provider_models
            return json.dumps(discover_provider_models(query or "ollama"), ensure_ascii=False)[:1200]

        if action == "brain_chat":
            from core.multi_brain import chat_with_fallback
            return json.dumps(chat_with_fallback(query or "Hello AYAT"), ensure_ascii=False)[:1200]

        if action == "github_tool":
            from core.dev_integrations import github_user_repos
            return json.dumps(github_user_repos(), ensure_ascii=False)[:1200]

        if action == "vercel_tool":
            from core.dev_integrations import vercel_list_projects
            return json.dumps(vercel_list_projects(), ensure_ascii=False)[:1200]

        if action == "discover_upgrades":
            from core.continuous_discovery import run_discovery_sweep
            return json.dumps(run_discovery_sweep(force=True), ensure_ascii=False)[:1200]

        return f"Unknown ayat_suite action '{action}'."
    except Exception as e:
        return f"ayat_suite error: {e}"
