# AYAT Remaining Blockers

Only items genuinely blocked by missing credentials, optional packages, or interactive hardware are listed here:

1. **Kokoro-82M (`hf_alpha`) Offline TTS (`BLOCKED - USER ACTION REQUIRED`)**
   - `KokoroAyatTTS.probe()` in the production `uv` Python runtime returned: `Neither kokoro nor edge_tts is installed in this Python environment.`
   - **Action**: Install `kokoro` (or `edge-tts`) in the production runtime if you want Kokoro-82M active alongside Gemini Live (`Aoede`).

2. **Groq API Key (`FAILED` / `BLOCKED - USER ACTION REQUIRED`)**
   - `discover_provider_models('groq')` returned `Invalid API Key`.
   - **Action**: Update `GROQ_API_KEY` in `.env` or `config/api_keys.json` if Groq inference is desired.

3. **Activepieces CE & RSSHub Instances (`NOT CONFIGURED`)**
   - `activepieces_mcp_url` / `activepieces_url` and `rsshub_url` are not set in `config/api_keys.json`.
   - **Action**: Start self-hosted Activepieces CE (compose template in `config/activepieces/docker-compose.yml`) and/or RSSHub and set their URLs/tokens in `AYAT HUB` -> `Tools, MCP & Activepieces`.

4. **Sarvam AI & Ollama (`NOT CONFIGURED`)**
   - `SARVAM_API_KEY` is not configured; local Ollama server is not running.

5. **Live Microphone/Speaker & Linphone SIP Calling Hardware E2E (`BLOCKED - USER ACTION REQUIRED`)**
   - Audio devices enumerate (`2` DirectSound inputs, `4` MME outputs), and `CallManager` / `notify_by_call` logic is tested, but real-ear Hindi/Urdu voice prosody, barge-in, and physical phone ringing require live interactive microphone/speaker and Linphone SIP extension `1002` registration.
