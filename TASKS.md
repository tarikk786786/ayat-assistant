# AYAT Assistant — Task Ledger

Status Legend:
- `[ ]` NOT STARTED
- `[~]` IN PROGRESS
- `[!]` BLOCKED
- `[?]` IMPLEMENTED BUT UNVERIFIED
- `[F]` FAILED TESTING
- `[X]` VERIFIED COMPLETE

## P0 — Critical Repairs
- [X] **P0.1 Git Tracking & Secret Hygiene** — Untracked `config/api_keys.json`, `config/audit_log.jsonl`, `config/owner_voiceprint.json`, `memory/call_history.json`, and runtime JSONs; updated `.gitignore`.
- [X] **P0.2 Emergency Mic Mute Enforcement** — Enforced `is_permitted("mic_enabled")` in `WakeWordDetector.feed()`, `main.py` PC mic callback, and `main.py` `_relay_phone_audio()`.
- [X] **P0.3 Honest DeepEval Evaluation** — Removed tautological echo in `evaluation/evaluate.py`; 683 deterministic cases passed, 317 open-ended LLM cases marked `NOT_TESTED`.
- [X] **P0.4 Nearby News Qt Signal & Source Filters** — Replaced worker-thread `QTimer.singleShot` with `_nearby_sig` and wired `Weather`, `Google News`, `YouTube`, `Instagram` checkboxes.
- [X] **P0.5 Cross-Platform Brain Integrity** — Normalized `\r\n` -> `\n` in `verify_brain_integrity()` and `refresh_brain_hashes()`.

## P1 — Unified Brain, Voice, Memory & Frontend
- [X] Unified Multi-Brain Provider (`providers/llm_multibrain.py`) & `main.py` `_on_text_command()` cloud-to-local fallback
- [?] Kokoro-82M `hf_alpha`/`hf_beta` Provider (`providers/tts_kokoro.py`) — registered in `providers/registry.py`; awaiting `kokoro>=0.9` & `edge-tts` install for live audio
- [?] Hey AYAT Wake-Word Enrollment (`core/wake_word.py`) — spectral template & honest fallback warning implemented; awaiting live voice enrollment
- [X] Memory Secret Guard, Deduplication & Export (`memory/memory_manager.py`)
- [X] 12-Hour AM/PM Clocks & AYAT Branding (`gui/window.py`, `gui/widgets.py`, `gui/overlays.py`)
- [?] Mobile Two-Way Calling (`core/call_manager.py`, `core/audio_resampler.py`, `dashboard/server.py`) — automated tests pass; physical iPhone/Android test pending
- [X] **Priority 1 & 2 — Non-Recursive MultiBrain Fallback & SHA-256 Cache** (`core/gemini.py`, `core/multi_brain.py`, verified via `tools/test_priority_requirements.py`)
- [X] **Priority 3 — Lazy `AyatControlCenter` Construction, Async Workers & Adaptive HUD Rendering** (`gui/ayat_hub.py`, `gui/hud.py`, `gui/window.py`) — note: external `AYAT-frontend-10ccaf0.patch` was not found on disk
- [X] **Priority 4 — Exposed `discover_upgrades` Action & Recurring 24h Discovery Scheduler** (`plugins/ayat_suite.py`, `core/continuous_discovery.py`)
- [X] Persistent Documentation Suite (`MASTER_REQUIREMENTS.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_STATUS.md`, `BUG_REPORT.md`, `TEST_REPORT.md`, `CHANGELOG.md`, `RUN_STATE.md`)

## Blocked / Failed Items
- [!] Install optional packages (`kokoro>=0.9`, `soundfile`, `edge-tts`, `mcp`, `pip-audit`, `openwakeword`, `faster-whisper`)
- [!] Replace invalid `GROQ_API_KEY`, populate `SARVAM_API_KEY`, and start local `Ollama` (`127.0.0.1:11434`)
- [!] Rotate API keys previously exposed in chat or earlier Git history before `588f30c`
- [F] `tools/test_window_control.py` — 3 failures (`minimize`, pretended monitor 2 position & size)
