# AYAT Project Memory

Permanent facts for future engineering sessions:
- Backend functionality and runtime verification MUST precede visual redesign.
- One authoritative settings service (`core/settings_service.py`, wrapped by `core/voice_guard.py`) persists atomically to `config/ayat_personality.json` — never silently discard registered fields (`kokoro_voice`, `tts_speed`, `resource_mode`, `daily_briefing_enabled`, `proactive_checkins`, etc.).
- Resource monitoring (`core/resource_governor.py`) reports **both** system RAM/CPU and AYAT process-tree RAM/CPU separately.
- `gui/ayat_hub.py` uses a bounded `ThreadPoolExecutor(max_workers=4)` with duplicate-request prevention and human-readable formatting (`_format_human`) instead of raw JSON dumps on user-facing pages.
- LiveKit (`core/livekit_calling.py`) is the preferred zero-SIM internet calling platform.
