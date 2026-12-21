# AYAT Security Report

## Verified Controls
- **Emergency Stop Enforcement**: `core/security_hub.is_emergency_stopped()` is enforced in `core/activepieces_gateway.py`, `core/mcp_registry.py`, `core/nearby_alerts.py` (`AwarenessMonitor`), and `providers/llm_multibrain.py`. Triggering emergency stop disables mic/camera permissions and stops `AWARENESS_MONITOR`.
- **Brain Integrity Verification**: `core/security_hub.verify_brain_integrity()` verified `6/6` protected files (`main.py`, `core/gemini.py`, `core/llm_client.py`, `core/tasks/brain.py`, `core/tasks/engine.py`, `providers/engine_pipeline.py`) against `config/brain_hashes.json`.
- **Tool Allowlist & Schema Validation**: `MultiBrainLLM.complete()` rejects tool calls outside the provided `tools` allowlist and validates `dict` arguments and required schema fields.
- **MCP Error & Untrusted Output Handling**: `isError=true` is propagated as `ok=False`, and external MCP / news payloads are wrapped via `wrap_untrusted()`.
- **Static Security Lint (`ruff`)**: `0` undefined names (`F821`), `0` self-assignments (`PLW0127`), `0` hardcoded password literals (`S105`/`S106`). (`323` unused imports `F401` and `174` `try-except-pass` `S110` remain across legacy modules.)
