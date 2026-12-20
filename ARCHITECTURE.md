# AYAT Assistant — Architecture Overview

## 1. Core Design Principles
- **Authoritative Single Brain**: Preserves Mark-LVIII's `main.py` asyncio Gemini Live session (`core/gemini.py`) and `providers/engine_pipeline.py`, protected by LF-normalized SHA-256 verification in `config/brain_hashes.json`.
- **Unified Multi-Provider Router**: `core/multi_brain.py` + `providers/llm_multibrain.py` routes `coding`, `reasoning`, `vision`, `offline`, and `general` tasks across 9 providers (Gemini, OpenRouter, DeepSeek, NVIDIA NIM, Hugging Face, Groq, AI/ML API, Sarvam AI, Ollama) and backs `main.py._on_text_command()` when the Gemini Live socket is offline.
- **Qt Main Thread Safety (`AGENTS.md`)**: Background threads (`main.py` asyncio loop, `gui/ayat_hub.py` news fetcher) never touch Qt widgets directly; they communicate exclusively via `pyqtSignal` (`_nearby_sig`, `_content_sig`, etc.).

## 2. Subsystem Map
- **Frontend (`gui/`)**: PyQt6 Quantum Reactor (`gui/reactor.py`, `gui/hud.py`), 12-hour AM/PM HUD (`gui/window.py`, `gui/widgets.py`), 18-section `AyatControlCenter` (`gui/ayat_hub.py`), overlays (`gui/overlays.py`, `gui/look.py`).
- **Voice & Audio (`core/tts.py`, `providers/tts_kokoro.py`, `core/wake_word.py`, `core/audio_resampler.py`, `core/echo.py`)**: Hinglish/Urdu normalization, Kokoro-82M (`hf_alpha`/`hf_beta`) + EdgeTTS fallback provider, spectral/ONNX wake-word detector, and continuous 20 ms fractional audio resampler (`3,000 pkts/60s`).
- **Memory & Knowledge (`memory/memory_manager.py`, `core/knowledge_library.py`, `core/backup_manager.py`)**: `long_term.json` with secret-storage guard, deduplication, export, SQLite FTS5 document index, and SHA-256 verified backups.
- **Calling & Mobile (`core/call_manager.py`, `core/telecom_adapters.py`, `dashboard/server.py`, `dashboard/static/app.html`)**: 11-state `CallManager`, `/ws/call-audio` bidirectional PCM streaming, WebRTC ICE/STUN/TURN config, and disabled-by-default PSTN/SIP/WhatsApp adapters.
- **Security (`core/security_hub.py`)**: mtime-cached permission store, emergency stop enforcing `mic_enabled=False` across all audio callbacks, path/ZIP traversal guards, untrusted content wrapping, and secret-redacted rotating JSONL audit logs.
