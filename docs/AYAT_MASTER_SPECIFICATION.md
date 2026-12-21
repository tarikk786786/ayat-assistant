# AYAT Master Specification

- **Calling Infrastructure**: **LiveKit WebRTC** (`core/livekit_calling.py`, `core/call_manager.py`, `core/telecom_adapters.py`, `dashboard/server.py`) is AYAT's permanent preferred internet-based two-way calling system (zero SIM, zero mandatory telephony charges, audio-only default for 8 GB i5 hardware, `ntfy` fallback, call recording disabled by default).
- **Proactive Calling**: P0 CRITICAL / P1 HIGH / P2 NORMAL / P3 LOW decision engine with quiet hours, duplicate suppression, and verification gating.
- **Security**: Paired device identity, short-lived HS256 LiveKit room tokens, replay nonces, consequential-action approval gates, and `is_emergency_stopped()` enforcement.
- **PC-Off Availability**: Clearly distinguishes local Windows PC runtime from externally hosted LiveKit/push services; local brain/tools are unavailable when Windows is powered off.
