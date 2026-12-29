# AYAT Rev34 — Complete Feature Reconciliation Matrix

- **Primary App**: `tarikk786786/ayat-assistant` (native Python 3.12 / PyQt6 HUD preserved)
- **Donor Repo**: `Happyworld786/AYAT-1` (Rev30 / Rev31 capabilities integrated)
- **On-disk modules scanned**: `24` actions, `2` plugins, `12` providers
- **Missing file references**: `0`

## Status Summary

- `auth_required`: **4**
- `broken`: **1**
- `config_required`: **4**
- `hardware_dependent`: **4**
- `implemented_verified_offline`: **15**
- `unsupported`: **1**

## Domain Matrix

| Domain | Feature | Source | Native UI Location | Status | Known Blocker |
| --- | --- | --- | --- | --- | --- |
| Intelligence | Single authoritative conversation controller | ayat-assistant | MainWindow / Quantum Reactor | `implemented_verified_offline` | Valid Gemini API key needed for live session |
| Intelligence | Adaptive multi-provider model routing | ayat-assistant | AYAT Hub -> AI Brain | `config_required` | Owner free-tier API keys required |
| Intelligence | OmniRoute loopback routing compatibility | AYAT-1 + ayat-assistant | Live Workbench -> API & Recovery | `config_required` | Owner must start OmniRoute and issue client key |
| Intelligence | Deep research & planning agents | ayat-assistant | AYAT Hub -> Research & Discovery | `implemented_verified_offline` | Live provider quota for synthesis |
| Intelligence | Proactive context-aware assistance | ayat-assistant | AYAT Hub -> Home & Companion | `implemented_verified_offline` | Live voice audition pending |
| Intelligence | Controlled self-improvement engine | ayat-assistant | AYAT Hub -> AI Brain & Upgrade Center | `implemented_verified_offline` | Owner approval mandatory before code changes |
| Voice | Indian female voice routing (hi-IN/ur-IN/hinglish/en-IN) | AYAT-1 + ayat-assistant | AYAT Hub -> Voice & Communication | `hardware_dependent` | Zero female Windows SAPI voices installed on host |
| Voice | Whisper.cpp b5907 + Silero VAD 6.2.0 offline STT | AYAT-1 + ayat-assistant | Providers Panel (whisper_cpp) | `implemented_verified_offline` | Physical mic & Hindi/Urdu accent testing pending |
| Voice | Bluetooth recovery & audio device switching | AYAT-1 + ayat-assistant | AYAT Hub -> Voice & Communication | `hardware_dependent` | Physical Bluetooth headset test required |
| Voice | Wake word, echo control, barge-in & relisten | ayat-assistant | AYAT Hub -> Voice & Communication | `hardware_dependent` | Real room acoustic echo & barge-in testing required |
| Personal Assistant | Email, calendar & OAuth PKCE connectors | ayat-assistant | AYAT Hub -> Connected Accounts | `auth_required` | Real Google/Microsoft OAuth client credentials |
| Personal Assistant | WhatsApp Business & Telegram Bot | ayat-assistant | AYAT Hub -> Connected Accounts | `auth_required` | Owner WABA/Bot tokens; personal WhatsApp stays manual |
| Personal Assistant | Reminders, daily routines & time-aware alerts | ayat-assistant | AYAT Hub -> Calendar, Goals & Reminders / Nearby Alerts | `implemented_verified_offline` | None for local routines |
| Personal Assistant | Travel, flights, docs & safe local calculator | AYAT-1 + ayat-assistant | Live Workbench -> Live Events (/calc) & Command Input | `implemented_verified_offline` | External travel API keys optional |
| Computer Control | Browser automation & read-only CDP live preview | AYAT-1 + ayat-assistant | Live Workbench -> Live Preview | `config_required` | Owner Chrome loopback CDP port & tab target ID |
| Computer Control | Desktop, window, app & file control | ayat-assistant | AYAT Hub -> Computer & Browser Permissions | `implemented_verified_offline` | Owner permission toggles |
| Computer Control | Coding helper & GitHub/Vercel integration | ayat-assistant | AYAT Hub -> Tools, MCP & API Hub | `auth_required` | Owner GitHub/Vercel tokens |
| Multimedia | TV mode & legitimate public Live TV streams | ayat-assistant | Header Channels / Movies & Entertainment | `implemented_verified_offline` | Real stream playback & rights check by owner |
| Multimedia | Screen understanding & camera integration | ayat-assistant | Screen Controls / Computer Permissions | `hardware_dependent` | Physical camera consent & vision model quota |
| Connectivity | MCP registry, discovery & staged read-only calls | ayat-assistant | AYAT Hub -> Tools, MCP & API Hub | `config_required` | Owner trusted MCP server registration |
| Connectivity | Calling & LiveKit / WebRTC companion | ayat-assistant | AYAT Hub -> Calling & Mobile Access | `auth_required` | LiveKit service & physical mobile audio |
| Multi-Device | Ed25519 read-only local device status (ayat.device.v1) | AYAT-1 + ayat-assistant | Live Workbench -> Devices & Logs | `implemented_verified_offline` | Cross-device TLS / Amazfit / mobile SDK pending |
| Multi-Device | Cross-platform OS & IoT adapters (macOS/Linux/Watch/Pi/ESP32) | AYAT-1 + ayat-assistant | Feature Registry | `unsupported` | Requires dedicated hardware & platform adapters |
| Memory | Encrypted recovery (AYAT_ENCRYPTED_RECOVERY_1) & migration | AYAT-1 + ayat-assistant | AYAT Hub -> Backup & Recovery / Live Workbench | `implemented_verified_offline` | None for offline encrypted export/import |
| Memory | Searchable knowledge FTS5 & memory manager | ayat-assistant | AYAT Hub -> Knowledge & Books / Memory | `implemented_verified_offline` | None |
| Monitoring | Unified event bus (ayat.event.v1) & 10-filter Live Workbench | AYAT-1 + ayat-assistant | AYAT Hub -> 17. System Diagnostics -> LIVE WORKBENCH | `implemented_verified_offline` | None |
| Monitoring | Optional mobile FastAPI dashboard | ayat-assistant | AYAT Hub -> Calling & Mobile Access | `broken` | Split opentelemetry-api (1.44.0 in USER_SITE vs 1.46.2 in uv Python) |
| Security | Emergency stop, brain hashes, audit logs & API-key health | ayat-assistant | AYAT Hub -> Security & Brain Integrity / Live Workbench | `implemented_verified_offline` | None |
| Performance | Resource governor & process-vs-system RAM telemetry | AYAT-1 + ayat-assistant | AYAT Hub -> System Diagnostics / Live Workbench | `implemented_verified_offline` | None |
