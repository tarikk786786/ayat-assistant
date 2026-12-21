# AYAT Architecture

- **Entry & Runtime**: `main.py` (`JarvisLive`) runs the asyncio voice/tool session in a background thread and coordinates `ui.py` / `gui/` on the Qt main thread.
- **AI Controller**: `core/multi_brain.py` + `core/gemini.py` + `providers/llm_multibrain.py` (bounded non-recursive fallback, capability routing, thread-safe response cache, multimodal vision forwarding).
- **Local Awareness**: `core/nearby_alerts.py` (Open-Meteo weather, Google News local RSS for Balasore/Odisha, YouTube RSS, RSSHub routes, SQLite `memory/awareness.db`, `AWARENESS_MONITOR`).
- **Gateway & MCP**: `core/activepieces_gateway.py` + `core/mcp_registry.py`.
- **Security & Resource Governance**: `core/security_hub.py` + `core/resource_governor.py`.
- **Memory**: `memory/long_term.json`, `memory/routines.json`, `memory/knowledge.db` (FTS5), `memory/awareness.db`.
