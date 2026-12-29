# Native AYAT Unified (`integration/native-ayat-unified`)

## Primary Architecture (Authoritative)
- **Native Python 3.12 / PyQt6 Desktop Application** (`tarikk786786/ayat-assistant`):
  - `main.py`, Quantum Reactor, animations, Companion / Mission / Knowledge / Connections / Security / System / TV mode, Setup, Controls, Look, Plugins, Memory, and AYAT Hub are **100% preserved untouched**.
  - **Zero** competing Node.js brain, **zero** browser dashboard replacement, **zero** Ollama or offline conversational LLM requirement.

## Integrated Rev30 / Rev31 Donor Capabilities (`Happyworld786/AYAT-1`)
| Module | Purpose |
| --- | --- |
| `core/runtime_pins.py` + `providers/stt_whisper.py` | SHA-256 pin verifier + optional `backend="whisper_cpp"` (`b5907` + Silero VAD `6.2.0`) |
| `core/multi_brain.py` | Opt-in loopback-only OmniRoute `3.8.56` router (`omniroute_discover`, `omniroute_chat`) |
| `core/recovery_crypto.py` + `core/backup_manager.py` | Wire-compatible `AYAT_ENCRYPTED_RECOVERY_1` (`PBKDF2-HMAC-SHA256 600k`, `AES-256-GCM`, AAD) |
| `core/legacy_migration.py` | Secret-stripping encrypted migration + deterministic rollback receipt |
| `core/device_status_v1.py` + `dashboard/server.py` | Ed25519 read-only `ayat.device.v1` + bounded JSON ingress + epoch fence + `POST /api/controller/stop` |
| `core/voice_routing_policy.py` | Exact Indian female `hi-IN`/`ur-IN`/`hinglish`/`en-IN` routing, bounded Bluetooth recovery, chunking |
| `core/capability_packs.py` | 14-pack single-authority fail-closed registry fenced on `is_emergency_stopped()` |
| `core/native_activity.py` | Read-only live activity, device, runtime & brain-integrity snapshot |
| `core/safe_calc.py` | Deterministic zero-`eval` recursive-descent `/calc` & slash parser |
| `core/cdp_preview.py` | Read-only loopback `960x540` JPEG CDP browser preview validator/client |
| `docs/rev30_reference/` | Reference SHA-256 pin manifests + 107-gate acceptance matrix |

## Attribution & Honest Remaining Notes
- Donor `Happyworld786/AYAT-1` (Rev30/Rev31) ideas and wire contracts integrated under isolated Python modules.
- Base `ayat-assistant` (`MARK 58 — JARVIS / FatihMakes`) is licensed under **CC BY-NC 4.0** (non-commercial only).
- **Live issues observed on this Windows PC**:
  - Gemini Live returned `1008: API key not valid` (owner must update valid key inside Settings/Connections).
  - Optional FastAPI mobile dashboard blocked by split `opentelemetry-api` (`1.44.0` in `USER_SITE` shadowing `1.46.2` in `uv` Python).
  - No female Windows SAPI voices installed for `hi-IN`, `ur-IN`, or `en-IN` (keep neural/Gemini Live voice pipeline).
  - `AYAT-1` Windows launcher test suite (`tests/launcher.test.mjs`) uses POSIX `SIGTERM`, which maps to hard `TerminateProcess` on Windows.
