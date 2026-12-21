# AYAT Capability Matrix (Reference)

See [reports/AYAT_CAPABILITY_MATRIX.json](../reports/AYAT_CAPABILITY_MATRIX.json) for machine-readable live verification statuses (`VERIFIED WORKING`, `FAILED`, `NOT CONFIGURED`, `BLOCKED - USER ACTION REQUIRED`, `UNSUPPORTED`).

- **AI Brain & Failover**: `VERIFIED WORKING` (Gemini, OpenRouter, DeepSeek, NVIDIA, Hugging Face, AI/ML API; Groq key invalid; Sarvam/Ollama not configured).
- **Local Awareness & Startup Briefing**: `VERIFIED WORKING` (5/5 cold-start Balasore/Odisha local news & weather runs).
- **Security & Emergency Stop**: `VERIFIED WORKING` (`is_emergency_stopped()`, `6/6` brain integrity, tool allowlist).
- **MCP & Activepieces Gateway**: `VERIFIED WORKING` (SDK ready in `uv` runtime, `NOT CONFIGURED` until user starts/configures Activepieces CE).
- **LiveKit Personal Calling & Decision Engine**: `VERIFIED WORKING` (`core/livekit_calling.py` token signing, pairing/revocation, replay protection, P0–P3 policy, emergency stop; live server/mobile push `NOT CONFIGURED` until `livekit_url`/`api_key`/`api_secret` + mobile app are configured).
- **Kokoro-82M & Hardware Voice E2E**: `BLOCKED - USER ACTION REQUIRED` (missing `kokoro`/`edge_tts` in `uv` Python; live mic/speaker/Linphone SIP requires interactive hardware session).
