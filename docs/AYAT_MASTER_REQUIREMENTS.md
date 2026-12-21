# AYAT Master Requirements

- **Owner**: Tarik Islam
- **Assistant**: AYAT (caring, affectionate Indian Muslim female personal AI companion)
- **Language Priority**: 1) Hindi & Urdu (Hindustani), 2) Hinglish, 3) English (only when explicitly requested or genuinely needed).
- **Architecture**: One authoritative runtime (`main.py`), one PyQt6 UI (`gui/`), one authoritative AI routing controller (`core/multi_brain.py` + `core/gemini.py`), SQLite + FTS5 local persistence.
- **Integrations**:
  - Activepieces CE (`core/activepieces_gateway.py`) as unified external connector gateway (verified via MCP `initialize` + `tools/list`), with native AYAT fallback.
  - RSSHub (`core/nearby_alerts.py`) wired into the hyperlocal awareness pipeline (`Balasore / Baleshwar -> Odisha -> India`).
  - Official `mcp` SDK (`core/mcp_registry.py`) supporting STDIO and Streamable HTTP / SSE with `isError` propagation.
- **Security**: `core/security_hub.py` (`is_emergency_stopped()`, `verify_brain_integrity()`, `wrap_untrusted()`, approval gates for consequential actions).
