# AYAT Rev32 — Native Full-Stack Integration Report (`integration/rev32-native-unified`)

## Authoritative Foundation
- **Primary App**: `tarikk786786/ayat-assistant` (Python 3.12 / PyQt6 native desktop HUD)
- **Rollback Tag**: `pre-rev32-e0f36ad`
- **Capability Donor**: `Happyworld786/AYAT-1` (Rev30 & Rev31 — zero browser replacement, zero competing Node.js brain, zero Ollama / offline LLM requirement)

## Frontend Preservation Proof (`docs/rev32_baseline_frontend_hashes.json`)
All **9 core native frontend files** are **byte-for-byte unchanged** (verified by SHA-256 in `tests/test_rev32_native_workbench.py`):
- `ui.py`, `gui/window.py`, `gui/hud.py`, `gui/reactor.py`, `gui/theme.py`, `gui/style.py`, `gui/widgets.py`, `gui/overlays.py`, `gui/workspaces.py`
- `gui/ayat_hub.py` received only **one additive `LIVE WORKBENCH` button** inside `# 17. System Diagnostics` that lazy-loads `gui/live_workbench_panel.py` on demand (all refreshes & optional CDP frames run on daemon threads via Qt signals — never blocking the Qt main thread).

## Capabilities Added in Rev32
- **`gui/live_workbench_panel.py`**: Native dark-themed widget matching `gui.theme.C` / `gui.style.hud_font` with 4 tabs: *Tasks & Packs*, *Devices & Logs*, *API & Recovery*, and *Live Preview* (read-only loopback CDP `960x540` JPEG).
- **`core/api_key_health.py`**: Non-leaking error classifier & cooldown tracker for `1008` / `API key not valid` / `401` / `403` / `429` / network errors with authorized fallback provider suggestions (no Ollama required; raw keys redacted).
- **Previously integrated in `407cfe2` + `e0f36ad`**: `core/runtime_pins.py`, `whisper_cpp` + Silero VAD `6.2.0` (`providers/stt_whisper.py`), opt-in loopback OmniRoute (`core/multi_brain.py`), `AYAT_ENCRYPTED_RECOVERY_1` (`core/recovery_crypto.py`, `core/backup_manager.py`, `core/legacy_migration.py`), Ed25519 `ayat.device.v1` + ingress hardening (`core/device_status_v1.py`, `dashboard/server.py`), `core/voice_routing_policy.py`, `core/capability_packs.py`, `core/native_activity.py`, `core/safe_calc.py`, `core/cdp_preview.py`.
- **Windows launcher fix (`AYAT-1` Draft PR #1, `71f6074`)**: All **`8 / 8`** tests in `tests/launcher.test.mjs` now pass on Windows (`LAUNCHER_FINAL_RC=0`).

## Honest Remaining Notes
- **Gemini Live API key**: Local key returns `1008: API key not valid` until updated inside **Connections → Connected Accounts / Settings**.
- **Optional FastAPI dashboard**: Split `opentelemetry-api` (`1.44.0` in `USER_SITE` shadowing `1.46.2` in `uv` Python); align versions or use an isolated `.venv` to enable `DashboardServer` alongside `websockets`.
- **Indian female Windows SAPI voices**: None installed on this PC for `hi-IN`/`ur-IN`/`en-IN` (keep neural/Gemini Live voice pipeline).
- **License**: Base `MARK 58 — JARVIS / FatihMakes` is **CC BY-NC 4.0** (non-commercial only).
- **Physical acceptance**: `0 / 107` owner-host gates certified (`main` preserved untouched).
