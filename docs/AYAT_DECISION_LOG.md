# AYAT Decision Log

- **2026-12-21**: Injected `truststore.inject_into_ssl()` in `main.py` so `uv` Python 3.12 trusts Windows Root CAs without disabling TLS verification.
- **2026-12-21**: Replaced startup `actions.web_search._news` with `core/nearby_alerts.fetch_nearby_news_and_alerts` + SQLite cache fallback and `20s` timeout; cleared legacy `"top world news today"` from `memory/routines.json` and `core/briefing.py`.
- **2026-12-21**: Added `is_emergency_stopped()` in `core/security_hub.py` to fix inverted `is_permitted("emergency_stop_active")` checks across Activepieces, MCP, AwarenessMonitor, and MultiBrain.
- **2026-12-21**: Added `core/resource_governor.py` (Normal, Balanced, Low-Power, Critical-Memory modes) for Intel Core i5 3rd gen / 8 GB RAM hardware constraints.
