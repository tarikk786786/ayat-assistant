# AYAT Assistant — Master Requirements Matrix

Status Legend: `[X]` VERIFIED COMPLETE · `[?]` IMPLEMENTED BUT UNVERIFIED · `[!]` BLOCKED · `[F]` FAILED TESTING · `[~]` IN PROGRESS · `[ ]` NOT STARTED

| ID | Requirement | Responsible Files | Status | Verification & Blockers |
|---|---|---|---|---|
| REQ-01 | Untrack secrets/runtime state & fix `.gitignore` | `.gitignore`, `core/security_hub.py` | `[X]` | Verified via `tools/test_p0_fixes.py` (`P0.1`). Prior commits hold old `config/api_keys.json`; key rotation required. |
| REQ-02 | Emergency mic mute across desktop, mobile & wake-word | `core/security_hub.py`, `core/wake_word.py`, `main.py` | `[X]` | Verified 0 audio frames queued while muted (`tools/test_p0_fixes.py`). |
| REQ-03 | Honest DeepEval evaluation (no tautological echo) | `evaluation/evaluate.py`, `evaluation/dashboard/build_dashboard.py` | `[X]` | 683 deterministic cases passed, 317 open-ended LLM cases marked `NOT_TESTED`. |
| REQ-04 | Thread-safe Nearby News Qt signal & source filters | `gui/ayat_hub.py`, `core/nearby_alerts.py` | `[X]` | `_nearby_sig` + `sources` filter verified (`tools/test_p0_fixes.py`). |
| REQ-05 | Cross-platform LF-normalized brain integrity | `core/security_hub.py`, `config/brain_hashes.json` | `[X]` | All 6 protected brain files pass SHA-256 (`tools/test_p0_fixes.py`). |
| REQ-06 | Unified 9-provider AI Brain in normal conversation | `core/multi_brain.py`, `providers/llm_multibrain.py`, `providers/registry.py`, `main.py` | `[X]` | Discovered in `providers.registry`, wired into `_on_text_command()` fallback & `test_multi_brain.py`. `GROQ_API_KEY` invalid; `Ollama` offline. |
| REQ-07 | AYAT Indian Muslim girlfriend personality & Tarik identity | `core/prompt.txt`, `core/voice_guard.py`, `memory/config_manager.py` | `[X]` | Verified in `test_realistic_workflows.py` & live window title. |
| REQ-08 | Kokoro-82M `hf_alpha`/`hf_beta` & Hinglish/Urdu TTS integration | `core/tts.py`, `providers/tts_kokoro.py`, `providers/registry.py` | `[?]` | Provider registered & normalization verified; live `kokoro>=0.9` / `edge-tts` synthesis awaiting `.venv` install (`[!]`). |
| REQ-09 | Genuine Hey AYAT wake-word detection & enrollment | `core/wake_word.py`, `gui/ayat_hub.py` | `[?]` | Honest warning when `models/hey_ayat.onnx` absent; spectral template enrollment wired, awaiting live mic sample. |
| REQ-10 | Shared memory with secret guard, dedup & export | `memory/memory_manager.py`, `core/backup_manager.py` | `[X]` | Verified via `test_realistic_workflows.py` & `test_ayat_upgrade.py`. |
| REQ-11 | Consistent 12-hour AM/PM clocks & AYAT HUD branding | `gui/window.py`, `gui/widgets.py`, `gui/overlays.py`, `gui/theme.py` | `[X]` | All user-facing HUD/log/task clocks converted to 12h AM/PM; `JARVIS` branding removed from UI. |
| REQ-12 | Two-way calling, 20 ms resampler & WebRTC ICE/STUN/TURN | `core/call_manager.py`, `core/audio_resampler.py`, `core/telecom_adapters.py`, `dashboard/server.py` | `[?]` | Automated 48kHz/44.1kHz (`3000 pkts/60s`) & `/ws/call-audio` passed; physical iPhone/Android LAN test pending. |
| REQ-13 | Continuous 24h discovery, API Hub & safe rollback | `core/api_hub.py`, `core/continuous_discovery.py`, `core/upgrader.py` | `[X]` | Verified via `test_api_hub.py` & `main.py` startup hooks. |
| REQ-14 | Windows 11 window control (`minimize` / multi-monitor) | `actions/window_control.py`, `tools/test_window_control.py` | `[F]` | 3 failures on `minimize` & virtual monitor 2 bounds in `test_window_control.py`. |
