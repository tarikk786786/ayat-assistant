# AYAT Security Audit

## Verified Security Controls (Commit `61c2bf2`)
- **Emergency Stop (`core/security_hub.py`, `core/call_manager.py`, `core/activepieces_gateway.py`, `core/mcp_registry.py`, `core/nearby_alerts.py`)**: Centralized `is_emergency_stopped()` blocks incoming & outgoing calls, call transitions (`accept_call`, `unmute`, `resume`, `mark_connected`), outbound notifications, Activepieces/MCP calls, and `AwarenessMonitor`.
- **LiveKit Cryptographic Device Identity (`core/livekit_calling.py`)**: Constant-time `hmac.compare_digest` verification of revocable `device_secret` hashes; short-lived HS256 JWT tokens.
- **Server-Side Approval Tickets (`core/livekit_calling.py`, `dashboard/server.py`)**: Replaced client-supplied `approved` booleans with single-use server-side tickets bound to `(device_id, command, canonical args SHA-256)`.
- **Strict Command & Settings Validation (`core/livekit_calling.py`, `core/settings_service.py`)**: Explicit `REMOTE_COMMAND_ALLOWLIST` with param type/required checks; `_parse_bool_strict()` prevents `"false"` -> `True`.
- **Brain Integrity & Static Checks**: `6/6` protected files intact against `config/brain_hashes.json`; `ruff` `F821,PLW0127,B006,E711,E712` clean; `diagnostics` redaction tested.
- **CI**: GitHub Actions `.github/workflows/ayat-ci.yml` configured.
