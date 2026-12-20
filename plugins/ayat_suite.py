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
        "'search_movies' (movie/streaming lookup), "
        "'github_discover' (GitHub repository discovery), "
        "'diagnostics' (RAM/CPU/disk/brain integrity), "
        "'backup_now' (create verified backup), "
        "'emergency_stop' (disable mic/camera immediately), "
        "'ooda_check' (run OODA self-improvement check)."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {
                "type": "STRING",
                "description": (
                    "One of: search_library, discover_books, import_doc, weather_alerts, "
                    "search_movies, github_discover, diagnostics, backup_now, emergency_stop, ooda_check"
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
            return "Emergency stop activated. Microphone and camera permissions are disabled."

        if action == "ooda_check":
            from core.ooda_improver import run_ooda_cycle
            res = run_ooda_cycle(apply_model_upgrade=True)
            return json.dumps(res, ensure_ascii=False)

        return f"Unknown ayat_suite action '{action}'."
    except Exception as e:
        return f"ayat_suite error: {e}"
