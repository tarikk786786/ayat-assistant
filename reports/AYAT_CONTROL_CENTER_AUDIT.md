# AYAT Control Center — Functional Repair & Audit Report

## Phase 1–2: Settings Architecture
- **Confirmed Bug Fixed**: `core/voice_guard.py:update_personality_config()` silently dropped `kokoro_voice` and `tts_speed` because they were missing from `DEFAULT_PERSONALITY`, and used non-atomic file writes.
- **Root Fix**: Created authoritative [core/settings_service.py](file:///C:/Users/tarik/.gemini/antigravity/scratch/ayat-assistant/core/settings_service.py) with typed schema validation (`SETTINGS_SCHEMA`), atomic temp-file + `os.replace` writes, thread-safe `RLock`, change listener callbacks, and explicit validation errors/warnings. Routed `core/voice_guard.py` through it.
- **Separated Independent Settings**: `daily_briefing_enabled`, `proactive_checkins`, `islamic_greetings`, `continuous_mode`, `wake_phrase`, `language_style`, `mode`, `kokoro_voice`, `tts_speed`, `resource_mode`, `camera_enabled`, `calling_audio_only`.

## Phase 3, 10–12: Frontend-Backend Communication & Clean UI
- **Bounded Worker Pool**: Replaced unbounded `threading.Thread` creation in `gui/ayat_hub.py:_run_async()` with a bounded `ThreadPoolExecutor(max_workers=4)` + in-flight duplicate-request suppression.
- **GUI-Thread Widget Safety**: Fixed `_t1` (`Voice & Communication`) where widget values were previously read on a background thread.
- **Human-Readable UI**: Added `_format_human()` to render readable `Label: Value` lines instead of raw JSON on user-facing pages (raw JSON preserved only in optional `_dev_mode`).
- **Readable Labels**: Replaced raw slugs (`hinglish_indian`, `roman_urdu`, `affectionate`) with `LANGUAGE_STYLE_LABELS` and `PERSONALITY_MODE_LABELS` via `QComboBox` `userData`.
- **LiveKit Controls**: Added `LIVEKIT STATUS` and `PAIR MOBILE` inside tab 12 (`Calling & Mobile Access`).

## Phase 8: Resource Monitoring
- Upgraded `core/resource_governor.py` to report **system RAM/CPU** and **AYAT process-tree RAM/CPU** independently, plus `background_threads` and 5 profiles (`auto`, `ultra_low_power`, `lightweight`, `balanced`, `performance`).
