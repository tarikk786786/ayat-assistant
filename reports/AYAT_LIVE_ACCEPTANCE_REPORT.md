# AYAT Live Acceptance Report

- **Production Runtime**: `C:\Users\tarik\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\pythonw.exe` (`main.py`, working dir `C:\Users\tarik\.gemini\antigravity\scratch\ayat-assistant`)
- **Live TLS / Gemini**: `truststore.inject_into_ssl()` verified `HTTPS` handshake to `generativelanguage.googleapis.com` and live `main.py` startup with zero `SSLCertVerificationError`. `chat_with_fallback` (`gemini`, `fast`) returned real response in `3127.9 ms`.
- **Live Providers**: `openrouter` (`25`), `deepseek` (`2`), `nvidia` (`25`), `huggingface` (`25`), `aimlapi` (`25`) **VERIFIED WORKING**; `groq` **FAILED** (`Invalid API Key`); `sarvam` / `ollama` **NOT CONFIGURED**.
- **Live Local Awareness**: `Balasore` local news + Open-Meteo weather **VERIFIED WORKING** across 5 cold-start runs.
- **Audio & Voice Hardware**: `2` DirectSound inputs, `4` MME outputs enumerated; `KokoroAyatTTS` **BLOCKED - USER ACTION REQUIRED** (`kokoro`/`edge_tts` not installed); live mic/speaker & Linphone SIP ringing **BLOCKED - USER ACTION REQUIRED**.
