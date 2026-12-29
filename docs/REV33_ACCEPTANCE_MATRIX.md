# AYAT Rev33 — Unified Native Backend & Frontend Acceptance Matrix

- **Branch**: `integration/rev33-native-optimized` (rollback tag: `pre-rev33-1421b72`)
- **Authoritative App**: `tarikk786786/ayat-assistant` (Python 3.12 / PyQt6 native desktop HUD)
- **Protected Frontend**: All 9 core UI files (`ui.py`, `gui/window.py`, `gui/hud.py`, `gui/reactor.py`, `gui/theme.py`, `gui/style.py`, `gui/widgets.py`, `gui/overlays.py`, `gui/workspaces.py`) **SHA-256 verified byte-for-byte unchanged**.
- **Protected Brain**: `6 / 6` digests intact (`tools/ayat_doctor.py --mode security` → `ok: true`).

## Real Footprint Benchmark (Windows `win32 x64`)
- New core modules import (`event_bus`, `feature_registry`, `native_activity`): **`6.05 ms`**
- Event bus throughput (`500` redacted pub/sub events): **`1.72 ms`** (`~3.4 µs/event`)
- Core Python process RSS: **`21.00 MiB`** *(while total host RAM stood at `91.4%` used — proving system RAM ≠ AYAT RSS)*

## Feature-to-UI Acceptance Matrix

| Capability | Implementation File(s) | Native Frontend Location | Truthful State | Automated Test | Physical / Owner Gate |
| --- | --- | --- | --- | --- | --- |
| Native HUD & Quantum Reactor | `ui.py`, `gui/window.py`, `gui/reactor.py` | MainWindow | `available` | SHA-256 byte-for-byte + Qt tests | Visual review on PC |
| Internal Event Bus (`ayat.event.v1`) | `core/event_bus.py` | Live Workbench → *Live Events* (10 filters) | `available` | PASS (`test_rev33_event_bus_and_registry.py`) | — |
| Feature-to-UI Registry | `core/feature_registry.py` | Live Workbench → *Feature Registry* | `available` | PASS (`test_rev33_event_bus_and_registry.py`) | — |
| Process RSS / Private / Threads | `gui/live_workbench_panel.py` | Live Workbench → *Tasks & Packs* | `available` | PASS (offscreen Qt) | — |
| API-Key Health & Redaction | `core/api_key_health.py` | Live Workbench → *API & Recovery* | `available` | PASS (`test_rev32_native_workbench.py`) | Update valid Gemini key |
| Whisper.cpp `b5907` + Silero VAD `6.2.0` | `core/runtime_pins.py`, `providers/stt_whisper.py` | Providers Panel (`whisper_cpp`) | `available` (staged) | PASS (real WAV + SHA-256 pins) | Physical mic / accents |
| Opt-In OmniRoute `3.8.56` Router | `core/multi_brain.py` | Connections → AI Brain | `not_configured` | PASS (mock loopback HTTP) | Owner free-tier key |
| Encrypted Recovery & Migration | `core/recovery_crypto.py`, `core/legacy_migration.py`, `core/backup_manager.py` | Backup & Recovery | `available` | PASS (Node 24 ↔ Python vector) | Owner passphrase test |
| Ed25519 Device Status (`ayat.device.v1`) | `core/device_status_v1.py`, `dashboard/server.py` | Live Workbench → *Devices & Logs* | `available` | PASS (Node 24 → Python vector) | Real phone/watch |
| Voice Routing & BT Recovery | `core/voice_routing_policy.py` | Voice & Communication | `not_configured` | PASS (`test_native_rev31_unified.py`) | No female SAPI voices; real BT |
| Read-Only CDP Live Preview | `core/cdp_preview.py` | Live Workbench → *Live Preview* | `not_configured` | PASS (validators) | Owner Chrome CDP tab |
| Safe Local Calculator | `core/safe_calc.py` | Command Input (`/calc`) | `available` | PASS (zero-`eval` parser) | — |
| OAuth / Gmail / Calendar / Outlook / MCP | `core/accounts_hub.py`, `core/mcp_registry.py` | Connections Workspace | `not_configured` | PASS (`38/38` named suites, 1 opt skip) | Owner OAuth credentials |
| Live TV (IPTV-org / Free-TV) | `core/live_tv.py` | Header *Channels* / TV Mode | `available` | PASS (`test_live_tv.py`) | Real stream playback |

## Named Native Test Suite Status
- `tests/test_native_workspaces.py` — **PASS**
- `tests/test_ayat_hub_deep.py` — **PASS**
- `tests/test_connection_management.py` — **PASS**
- `tests/test_remote_mcp_acceptance.py` — **PASS** (1 optional SDK skip)
- `tests/test_settings_and_resources.py` — **PASS**
- `tests/test_voice_responsiveness.py` — **PASS**
- `tests/test_voice_and_perf.py` — **PASS**
- `tests/test_voice_measurement.py` — *Not present in repository*
- **Combined 7 suites**: **`38 passed, 1 skipped, 19 subtests passed in 2.08s`**
- **Windows launcher suite (`AYAT-1/tests/launcher.test.mjs`, `71f6074`)**: **`8 passed, 0 failed`**
