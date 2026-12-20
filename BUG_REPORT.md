# AYAT Assistant — Bug Report

| ID | Severity | Component | Description | Status |
|---|---|---|---|---|
| BUG-01 | Critical | Git / `config/` | `config/api_keys.json` & runtime JSONs were tracked in Git history | Fixed in working tree (`588f30c`); old history remains until user approves `filter-repo` & rotates keys |
| BUG-02 | Critical | `core/wake_word.py`, `main.py` | Emergency mute did not gate `WakeWordDetector.feed()` & phone relay | Fixed (`588f30c`) & verified (`test_p0_fixes.py`) |
| BUG-03 | Critical | `evaluation/evaluate.py` | `_execute_case()` echoed `expected_behavior` as `actual` | Fixed (`588f30c`); open-ended LLM cases now marked `NOT_TESTED` |
| BUG-04 | High | `gui/ayat_hub.py` | Section 13 used `QTimer.singleShot` from a worker thread & ignored source checkboxes | Fixed (`588f30c`) via `_nearby_sig` & `sources` param |
| BUG-05 | High | `core/security_hub.py` | `verify_brain_integrity()` hashed raw bytes without `\r\n` -> `\n` normalization | Fixed (`588f30c`) |
| BUG-06 | High | `providers/llm_multibrain.py`, `main.py` | `chat_with_fallback()` was called with invalid kwargs (`task`, `prefer_local`, `system_prompt`) | Caught by `test_realistic_workflows.py` and fixed |
| BUG-07 | Medium | `gui/window.py`, `gui/widgets.py` | Several HUD/log/task timestamps still used 24h `%H:%M` | Fixed to 12h AM/PM (`%I:%M %p`) |
| BUG-08 | Medium | `actions/window_control.py` | `tools/test_window_control.py` fails 3 assertions (`minimize`, monitor 2 bounds) on Windows 11 | Open (`[F]`) |
