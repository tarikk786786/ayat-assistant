# AYAT Architecture

- **Entry & Runtime**: `main.py` (`JarvisLive`) runs the asyncio voice/tool session in a background thread and coordinates `ui.py` / `gui/` on the Qt main thread.
- **AI Controller**: `core/multi_brain.py` + `core/gemini.py` + `providers/llm_multibrain.py` (bounded non-recursive fallback, capability routing, thread-safe response cache, multimodal vision forwarding).
- **Local Awareness**: `core/nearby_alerts.py` (Open-Meteo weather, Google News local RSS for Balasore/Odisha, YouTube RSS, RSSHub routes, SQLite `memory/awareness.db`, `AWARENESS_MONITOR`).
- **Gateway & MCP**: `core/activepieces_gateway.py` + `core/mcp_registry.py`.
- **Calling & Mobile Companion**: `core/livekit_calling.py` (preferred WebRTC internet calling + proactive P0–P3 decision engine + device pairing/replay auth) + `core/call_manager.py` + `core/telecom_adapters.py` + `dashboard/server.py` (`/api/call/livekit/*`).
- **Security & Resource Governance**: `core/security_hub.py` + `core/resource_governor.py`.
- **Memory**: `memory/long_term.json`, `memory/routines.json`, `memory/knowledge.db` (FTS5), `memory/awareness.db`.

## Life Intelligence
- `core/life_intelligence.py`: lightweight offline contextual candidate ranking, quiet/busy/rest/safety gates, short-lived explicit observations and a small SQLite idempotency ledger (`memory/life_context.db`). No additional scheduler or LLM; `JarvisLive._routine_checkin` uses the existing routine engine and current Live voice session. The old generic check-in remains available with the Life Intelligence option disabled.
- `plugins/ayat_life_context.py`: explicit self-report and status tool. `gui/ayat_hub.py` Home & Companion exposes settings, observation recording/clearing and food connector setup.
- `core/life_food.py` stages the official Swiggy MCP endpoints unapproved; commerce execution is blocked in the registry until transactional approvals are supported. Existing weather snapshots are reused only if location permission, matching configured city and freshness permit; no extra polling.
