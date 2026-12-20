# AYAT Assistant — Task Ledger

Status Legend:
- `[ ]` Pending
- `[~]` In progress
- `[x]` Implemented and verified
- `[!]` Blocked
- `[?]` Implemented but awaiting runtime verification

## P0 — Critical Fixes
- [x] **P0.1 Git Tracking & Secret Hygiene**: Untracked `config/api_keys.json`, `config/audit_log.jsonl`, `config/owner_voiceprint.json`, `config/permissions.json`, `config/call_policy.json`, `config/nearby_alerts.json`, `config/improvement_history.json`, `config/model_upgrades.json`, `config/upgrade_state.json`, `config/mcp_registry.json`, `memory/call_history.json`, `memory/routines.json` from Git index and updated `.gitignore` (verified via `tools/test_p0_fixes.py`). Note: prior commits in Git history contained `config/api_keys.json` — key rotation & explicit approval required before rewriting Git history.
- [x] **P0.2 Emergency Mic Mute Enforcement**: Enforced `core.security_hub.is_permitted("mic_enabled")` in `WakeWordDetector.feed()`, `main.py` PC mic callback, and `main.py` `_relay_phone_audio()` (verified 0 frames queued while muted via `tools/test_p0_fixes.py`).
- [x] **P0.3 Honest DeepEval Evaluation**: Removed tautological `expected_behavior` echo in `evaluation/evaluate.py`; mapped deterministic/module categories to real checks and marked open-ended live-LLM-judge categories as `NOT_TESTED` without fabricating scores.
- [x] **P0.4 Nearby News Qt Signal & Filters**: Replaced worker-thread `QTimer.singleShot` in `gui/ayat_hub.py` Section 13 with `pyqtSignal(str, str, bool)` (`_nearby_sig`) and wired `Weather`, `Google News`, `YouTube`, `Instagram` checkboxes to `core/nearby_alerts.fetch_nearby_news_and_alerts(..., sources=...)` (verified offscreen via `tools/test_p0_fixes.py`).
- [x] **P0.5 Cross-Platform Brain Integrity**: Normalized `\r\n` -> `\n` in `core/security_hub.verify_brain_integrity()` and `refresh_brain_hashes()`, and verified all 6 protected brain files pass SHA-256 verification (`tools/test_p0_fixes.py`).

## P1 — Core Capabilities & Integrations
- [x] AYAT Identity, Tarik Creator Branding & Indian Muslim Companion Persona (`core/prompt.txt`, `memory/config_manager.py`, `gui/theme.py`)
- [?] Kokoro-82M `hf_alpha` / `hf_beta` & `EdgeTTS` (`en-IN-NeerjaNeural`) integration (`core/tts.py`, `providers/registry.py`) — `normalize_hinglish_urdu` and code paths verified; live `kokoro>=0.9` / `edge-tts` runtime synthesis awaiting installation in `.venv` (`[!]`)
- [?] Custom `"Hey AYAT"` Wake-Word Enrollment & Spectral Template Detector (`core/wake_word.py`, `AYAT HUB -> 2. Voice & Communication`) — honest fallback warning shown when `models/hey_ayat.onnx` is absent; awaiting user voice enrollment / ONNX model
- [x] Quantum Reactor HUD & 18-Section Interactive `AYAT HUB` (`gui/reactor.py`, `gui/hud.py`, `gui/look.py`, `gui/ayat_hub.py`)
- [x] 12-Hour AM/PM Clock with Timezone (`gui/window.py`) & Location-Aware Breaking News/Alerts (`core/nearby_alerts.py`)
- [x] Two-Way Calling System: 20 ms Continuous Fractional Resampler (`3,000 pkts / 60s`), `CallManager` 11-state lifecycle, `/ws/call-audio`, WebRTC ICE/STUN/TURN config (`core/audio_resampler.py`, `core/call_manager.py`, `core/telecom_adapters.py`, `dashboard/server.py`, `dashboard/static/app.html`)
- [?] Live over-the-air iPhone Safari / Android Chrome two-way call — automated server/resampler tests passed; physical mobile device test awaiting LAN pairing
- [x] Knowledge & Books FTS5 Library, Obsidian Export, OpenLibrary & Gutenberg (`core/knowledge_library.py`)
- [x] Safe Opt-In Upgrader & OODA Self-Improvement Loop (`core/upgrader.py`, `core/ooda_improver.py`) + Verified Backups including `memory/long_term.json` (`core/backup_manager.py`)
- [x] Worldwide API Discovery & Integration Hub (`core/api_hub.py`) + Continuous 24h Discovery & Upgrade Center (`core/continuous_discovery.py`) wired into `main.py`
- [x] Multi-Provider AI Brain (`core/multi_brain.py`: Gemini, OpenRouter, DeepSeek, NVIDIA NIM, Hugging Face, AI/ML API, Ollama, Sarvam AI) + GitHub & Vercel Tools (`core/dev_integrations.py`)

## Blocked / Requires User Input or External Approval
- [!] Optional Python packages (`kokoro>=0.9`, `soundfile`, `edge-tts`, `mcp`, `pip-audit`, `openwakeword`, `faster-whisper`) — not installed in `uv`-managed base Python; require user approval to install
- [!] `GROQ_API_KEY` — provided key returned `Invalid API Key` from Groq API (replace in `.env` if Groq fast routing is desired)
- [!] `SARVAM_API_KEY` — empty in `.env`; add key for Hindi/Hinglish Sarvam STT/TTS
- [!] Local `Ollama` — not running on `127.0.0.1:11434` for offline LLM fallback
- [!] `tools/test_window_control.py` — 3 failures observed on Windows 11 multi-monitor/minimize timing (`minimize`, pretended monitor 2 position & size)
