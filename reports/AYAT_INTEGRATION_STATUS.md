# AYAT Integration Status

| Integration | Status | Evidence |
|---|---|---|
| Google Gemini / Gemini Live | **Connected and verified** | `truststore` TLS + live `chat_with_fallback` (`fast`) verified |
| OpenRouter / DeepSeek / NVIDIA / HF / AI/ML API | **Connected and verified** | Live `discover_provider_models` returned `25 / 2 / 25 / 25 / 25` models |
| Groq | **Connected and verified** | `11` models discovered; live `openai/gpt-oss-120b` inference `ok: True` (`1168.5 ms`) |
| Sarvam AI | **Missing credentials** | `SARVAM_API_KEY` not configured |
| Ollama | **Disabled / Unavailable** | Excluded from default routing per permanent hardware rules |
| Local News & Weather (Balasore/Odisha) | **Connected and verified** | 5/5 cold-start runs returned live headlines + Open-Meteo weather |
| Activepieces CE Gateway | **Missing credentials** | `activepieces_mcp_url` not set; HTTP 200 alone rejected as unverified |
| RSSHub | **Missing credentials** | `rsshub_url` not set; pipeline hook wired and tested offline |
| LiveKit WebRTC Personal Calling | **Configured logic verified / server missing** | Crypto auth, approval tickets, allowlist, P0–P3 policy tested; server keys unset |
| Asterisk / Linphone SIP (`1002`) | **Unavailable** | Awaits WSL Asterisk / mobile SIP registration |
| MCP Registry (`mcp` SDK) | **Connected and verified (SDK)** | `sdk_available=True` in `uv` runtime; `isError` & auth forwarding fixed |
| Kokoro-82M (`hf_alpha`) | **Missing dependency** | Neither `kokoro` nor `edge_tts` installed in `uv` Python |
