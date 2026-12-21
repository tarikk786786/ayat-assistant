# AYAT Remaining Blockers

Only genuine external credential, optional-dependency, or physical hardware blockers remain:

1. **Groq API Key**: Current key in `.env` fails with `401 invalid_api_key` — replace at <https://console.groq.com/keys>.
2. **Kokoro-82M (`hf_alpha`) Offline TTS**: Neither `kokoro` nor `edge_tts` is installed in the production `uv` Python runtime.
3. **LiveKit Server & Mobile Push**: `livekit_url`, `livekit_api_key`, `livekit_api_secret` are unset; real two-way WebRTC media & Android/iOS lock-screen push (FCM/APNs/PushKit/CallKit) require a live server and physical mobile devices.
4. **Activepieces CE, RSSHub & Sarvam AI**: Optional self-hosted/API URLs and keys are not yet configured in `config/api_keys.json`.
5. **Physical Audio / Multi-DPI Hardware Verification**: Real-ear Hindi/Urdu voice prosody, barge-in, Linphone SIP (`1002`), and physical 1024x768–4K / 100%–200% DPI visual checks require interactive user verification.
