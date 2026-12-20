# AYAT Assistant — Autonomous Task Ledger

## Completed
- [x] AYAT Identity, Tarik Creator Branding & Indian Muslim Companion Persona (`core/prompt.txt`, `memory/config_manager.py`)
- [x] Sweet Indian Female Voice (`Aoede` Gemini Live + `en-IN-NeerjaNeural` EdgeTTS + `hf_alpha`/`hf_beta` Kokoro defaults + `normalize_hinglish_urdu`)
- [x] Custom `"Hey AYAT"` Wake-Word Enrollment & Spectral Template Detector (`core/wake_word.py`, `AYAT HUB -> 2. Voice & Communication`)
- [x] Quantum Reactor HUD & 18-Section Interactive `AYAT HUB` (`gui/reactor.py`, `gui/hud.py`, `gui/look.py`, `gui/ayat_hub.py`)
- [x] 12-Hour AM/PM Clock with Timezone (`gui/window.py`) & Location-Aware Breaking News/Alerts (`core/nearby_alerts.py`)
- [x] Two-Way Calling System with 20 ms Continuous Fractional Resampler (`3,000 pkts / 60s`), `CallManager` 11-state lifecycle, `/ws/call-audio`, and WebRTC ICE/STUN/TURN config (`core/audio_resampler.py`, `core/call_manager.py`, `core/telecom_adapters.py`, `dashboard/server.py`, `dashboard/static/app.html`)
- [x] Knowledge & Books FTS5 Library, Obsidian Export, OpenLibrary & Gutenberg (`core/knowledge_library.py`)
- [x] Security Hub, Emergency Stop, Redacted Audit Log, Path/Zip Traversal Guards & Verified Backups including `memory/long_term.json` (`core/security_hub.py`, `core/backup_manager.py`)
- [x] Safe Opt-In Upgrader & OODA Self-Improvement Loop (`core/upgrader.py`, `core/ooda_improver.py`)
- [x] Worldwide API Discovery & Integration Hub (`core/api_hub.py`) + Continuous Discovery & Upgrade Center (`core/continuous_discovery.py`) wired into `main.py` 24h startup schedulers
- [x] Multi-Provider AI Brain (Gemini, OpenRouter, DeepSeek, NVIDIA NIM, Hugging Face, AI/ML API, Ollama, Sarvam AI) + GitHub & Vercel Tools (`core/multi_brain.py`, `core/dev_integrations.py`)
- [x] DeepEval `4.3.7` Evaluation Suite (`evaluation/`, 1,000 main + 150 held-out + 20 E2E scenarios + Plotly dashboard)
- [x] Desktop & Start Menu Shortcuts (`AYAT.lnk`, `AYAT Controls/`) + Private GitHub Repo (`tarikk786786/ayat-assistant`)

## Blocked / Requires User Input or External Approval
- [ ] Optional Python packages in `uv`-managed base Python (`kokoro>=0.9`, `soundfile`, `edge-tts`, `mcp`, `pip-audit`, `openwakeword`, `faster-whisper`) — require user approval to install into a dedicated `.venv`
- [ ] `GROQ_API_KEY` — provided key returned `Invalid API Key` from Groq API (needs a valid Groq key in `.env` if Groq fast routing is desired)
- [ ] `SARVAM_API_KEY` — empty in `.env`; add key for Hindi/Hinglish Sarvam STT/TTS
- [ ] Local `Ollama` — install/start Ollama on `127.0.0.1:11434` for offline LLM fallback
- [ ] Live over-the-air iPhone Safari / Android Chrome two-way call test — pair phone via **CONTROLS -> Remote Control** over LAN HTTPS
- [ ] Custom `models/hey_ayat.onnx` — optional if you record/train a neural ONNX model; `models/hey_ayat_template.npz` enrollment works today via **AYAT HUB -> 2. Voice & Communication**
