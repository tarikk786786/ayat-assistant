# AYAT Physical Testing, Validation & Acceptance Report

- **Date:** 2026-12-22 (`2026-12-22T22:33:29+05:30`)
- **Repository:** `https://github.com/tarikk786786/ayat-assistant`
- **Branch / Base Commit:** `ayat-upgrade` / `1ef563a5fe33b28b2235bb1c289e7e6eb3170d61`
- **Rollback Tags:** `pre-voice-perf-76164d8`, `pre-codex-merge-9b05c0b`
- **Platform:** Windows 11 (`10.0.26300-SP0`), Python `3.12.13` (`uv` production runtime)
- **Candidate Build Tested:** `dist\ayat-candidate-of6u6vzq\AYAT\AYAT.exe`
- **Allowed Status Legend:** `PASS` | `FAIL` | `BLOCKED` | `MANUAL REQUIRED` | `AUTOMATED PASS`

> No secrets, API keys, or private credentials are printed or included in this report. No human-ear audio, physical webcam, Bluetooth reconnect, or mobile calling tests are claimed as passed without interactive execution.

---

## 1. Executive Summary Matrix

| Area | Status | Key Evidence |
|---|---|---|
| Packaged `AYAT.exe` build & physical window launch | **PASS** | `BUILD_OK` (`29.00 MB` launcher / `460.18 MB` tree, `2m44s`); Win32 `EnumWindows` confirmed `AYAT — AYAT · MADE BY TARIK` (`1192×879`), zero exception dialogs, alive after 12s (`217.42 MB` RAM, `40` threads, `6.20%` CPU) |
| Live desktop shortcut (`AYAT.lnk`) & runtime | **PASS** | Target points to `uv` `pythonw.exe` + `main.py`; PID `4272` settled at `154.42 MB` RAM / `49` threads; restarted cleanly as PID `19512` (`249.18 MB` RAM, `53` threads during 10s warm-up) |
| Full automated diagnostics (`tools/ayat_doctor.py --mode full`) | **AUTOMATED PASS** | `ok: true`, `10.35s` (down from `36.13s` after fixing emergency-stop recursion); `pytest_rc: 0`, `upgrade_rc: 0`, `priority_rc: 0`, `ruff_rc: 0`; `104 passed, 2 skipped, 240 subtests passed in 4.27s`, `REMAIN_TMP=0` |
| Pronunciation normalization & HTTP keep-alive pool | **AUTOMATED PASS** | `tests/test_voice_and_perf.py`: `3 passed in 0.19s`; Groq `openai/gpt-oss-120b` cold `1264.7 ms` -> warm pooled `710.1 ms` (`43.8%` faster) |
| Synthetic `EchoGuard` echo rejection & barge-in stop | **AUTOMATED PASS** | 50 synthetic tests: `echo_false_triggers=0`, `echo_median_ms=0.2255`, `echo_p95_ms=0.4534`, `stop_median_ms=0.0005`, `stop_p95_ms=0.0016` |
| Live cloud AI providers (`truststore` TLS) | **PASS** | `gemini`, `groq`, `openrouter`, `deepseek`, `nvidia`, `huggingface`, `aimlapi` all returned `ok=True` |
| Balasore/Odisha local news & weather | **PASS** | `news_ok=True` (`3` live headlines), `weather_ok=True` |
| Audio device enumeration (Windows) | **PASS** | `2` DirectSound input devices + `4` MME output devices detected in `uv` runtime |
| MCP SDK availability | **AUTOMATED PASS** | `mcp_sdk=True`, `mcp_servers=1` |
| `ollama` local LLM provider | **BLOCKED** | `ok=False` (`Direct IP access is not allowed`); excluded from default routing per permanent hardware rules |
| `sarvam` Hindi/Hinglish STT/TTS | **BLOCKED** | `ok=False` (`count=2`, credentials not configured) |
| Kokoro-82M (`hf_alpha`) / `edge_tts` / local VAD packages | **BLOCKED** | Not installed in `uv` Python (`kokoro`, `edge_tts`, `scipy`, `faster_whisper`, `silero_vad`, `webrtcvad`, `noisereduce`, `pyrnnoise` all absent) |
| Activepieces CE & LiveKit Server | **BLOCKED** | `activepieces=NOT CONFIGURED`, `livekit=NOT CONFIGURED` |
| Real-ear Hindi/Urdu/Hinglish conversation & prosody | **MANUAL REQUIRED** | Requires interactive speaking/listening check with human ear & microphone |
| Physical microphone distance, fan/TV noise & BT reconnect | **MANUAL REQUIRED** | `Headphones (BT-V09M)` enumerated, but physical unplug/reconnect and acoustic noise tests require user interaction |
| Physical webcam capture & screen-awareness permission | **MANUAL REQUIRED** | `cv2` installed; camera hardware capture withheld pending explicit user permission |
| Linphone SIP (`1002`) / real two-way mobile calling | **MANUAL REQUIRED** | Requires WSL Asterisk / LiveKit server + physical phone registration and audio call test |
| Extended soak tests (`30m` / `2h` / `8h`) | **MANUAL REQUIRED** | Not executed in this short verification window |

---

## 2. Candidate Executable Repair & Physical Launch Verification

### Root Causes Resolved
1. `dist\ayat-candidate-06uc2nwt\AYAT\AYAT.exe` (built from `evaluation\.venv`) showed exception popup: `No module named 'sounddevice'`.
   - **Fix:** Build using `uv` production Python (`C:\Users\tarik\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\python.exe`) with `AYAT_BUILD_SITE` pointing to production `site-packages` (keeping `evaluation\.venv\Scripts\pyinstaller.exe` fallback to respect PEP 668).
2. `dist\ayat-candidate-z878q59z\AYAT\AYAT.exe` showed exception popup: `No module named 'websockets'` (`RAM_MB=100.29`, `THREADS=28`).
   - **Fix (`build_windows_exe.py`):** Replaced single-path `_detect_base_site()` with multi-path `_detect_base_sites()` supporting `os.pathsep`-delimited `AYAT_BUILD_SITE` plus automatic inclusion of `site.getusersitepackages()` (`C:\Users\tarik\AppData\Roaming\Python\Python312\site-packages`). Added `"websockets"` and `"truststore"` to optional hidden imports and forwarded all paths via `--paths` and `PYTHONPATH`.

### Verified Candidate Build (`dist\ayat-candidate-of6u6vzq\AYAT\AYAT.exe`)
- **Build Exit Code:** `0` (`2m44s`)
- **Launcher Size:** `29.00 MB` (`30,408,065` bytes)
- **Installed Tree Size:** `460.18 MB` (`482,535,666` bytes)
- **Win32 Physical Window Probe (`EnumWindows` / `EnumChildWindows`):**
  - `LAUNCHED_PID=24228`
  - `ALIVE_AFTER_12S=True`, `EXIT_CODE=None`
  - `RAM_MB=217.42`, `THREADS=40`, `IDLE_CPU_PCT=6.20` (12s post-launch sample)
  - `VISIBLE_WINDOWS_COUNT=1`
  - Window: `hwnd=3344438`, class=`Qt6121QWindowIcon`, title=`AYAT — AYAT · MADE BY TARIK`, size=`(1192, 879)`, child dialog text=`[]`
  - Exception dialogs: **None**
  - Clean termination confirmed (`CLEANUP_DONE`).
- **Lint check (`build_windows_exe.py`):** Fixed both warnings (`I001` import sorting including moving `site`/`sysconfig` to top level, and `PLW1510` explicit `check=False`). `ruff check build_windows_exe.py` now exits `0` (`All checks passed!`). Note: the candidate `AYAT.exe` in `dist\ayat-candidate-of6u6vzq\AYAT` was built prior to the subsequent `core/security_hub.py` + `core/call_manager.py` emergency-stop recursion fix; rebuild `AYAT.exe` when packaging the next release.

---

## 3. Live Desktop Shortcut & Runtime Process

- **Shortcut:** `C:\Users\tarik\Desktop\AYAT.lnk`
  - Target: `C:\Users\tarik\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\pythonw.exe`
  - Args: `"C:\Users\tarik\.gemini\antigravity\scratch\ayat-assistant\main.py"`
  - Working Directory: `C:\Users\tarik\.gemini\antigravity\scratch\ayat-assistant`
- **Prior Run Observation:** PID `4272` (started `22-12-2026 22:21:19`): `274.06 MB` RAM / `52` threads initially -> settled to `154.42 MB` RAM / `49` threads. Exited during/after candidate `AYAT.exe` launch (not present afterward).
- **Restarted Live Process:** Restarted via `explorer.exe "C:\Users\tarik\Desktop\AYAT.lnk"` -> `PID=19512`, `pythonw.exe`, `249.18 MB` RAM, `53` threads, `23.1%` CPU (10s startup warm-up sample), started `2026-12-22T22:33:50.229217`.

---

## 4. Live Provider, News & Latency Probes (`uv` Python + `truststore`)

| Probe | Status | Observed Result |
|---|---|---|
| `gemini` | **PASS** | `ok=True`, `1715.7 ms`, `count=0` |
| `groq` | **PASS** | `ok=True`, `count=11`, `671.2 ms` |
| `groq` (`openai/gpt-oss-120b` pool benchmark) | **AUTOMATED PASS** | Cold `1264.7 ms` -> warm pooled `710.1 ms` (`43.8%` faster) |
| `openrouter` | **PASS** | `ok=True`, `count=25`, `1322.3 ms` |
| `deepseek` | **PASS** | `ok=True`, `count=2`, `623.4 ms` |
| `nvidia` | **PASS** | `ok=True`, `count=25`, `508.4 ms` |
| `huggingface` | **PASS** | `ok=True`, `count=25`, `1137.5 ms` |
| `aimlapi` | **PASS** | `ok=True`, `count=25`, `1380.0 ms` |
| `ollama` | **BLOCKED** | `ok=False` (`Direct IP access is not allowed`; excluded by rules) |
| `sarvam` | **BLOCKED** | `ok=False` (`count=2`, not configured) |
| Balasore news & weather | **PASS** | `news_ok=True` (`3` headlines), `weather_ok=True` |
| `activepieces` | **BLOCKED** | `NOT CONFIGURED` |
| `livekit` | **BLOCKED** | `NOT CONFIGURED` |
| `mcp_sdk` | **AUTOMATED PASS** | `mcp_sdk=True`, `mcp_servers=1` |

---

## 5. Audio Hardware & Installed Voice Dependencies (`uv` Python)

- **Input Devices (`directsound`, 2):**
  1. `Microphone Array (Intel® Smart Sound Technology for Digital Microphones)`
  2. `Microphone (USB Audio Device)`
- **Output Devices (`mme`, 4):**
  1. `Headphones (BT-V09M)`
  2. `Speakers (USB Audio Device)`
  3. `Speakers (Realtek(R) Audio)`
  4. `MON-0069 (2- HD Audio Driver for Display Audio)`
- **Installed:** `sounddevice`, `numpy`, `onnxruntime`, `piper`, `google.genai`, `httpx`, `cv2`.
- **Missing (optional):** `scipy`, `faster_whisper`, `kokoro`, `edge_tts`, `silero_vad`, `webrtcvad`, `noisereduce`, `pyrnnoise`.
- **50 Synthetic `EchoGuard` Tests (`AUTOMATED PASS`):**
  - `echo_false_triggers=0`
  - `echo_median_ms=0.2255`, `echo_p95_ms=0.4534`
  - `stop_median_ms=0.0005`, `stop_p95_ms=0.0016`

---

## 6. Hygiene & Follow-Up Fixes Applied

- **P0 Emergency-Stop Mutual Infinite Recursion (`PASS` / Fixed):** Tracing orphaned `config/permissions-*.tmp` files uncovered a critical mutual recursion: `core/security_hub.py:trigger_emergency_stop()` called `CALL_MANAGER.emergency_stop()`, which called `trigger_emergency_stop("CallManager emergency stop")` back ~578 times per invocation (**2,892** `os.replace` writes in one `pytest` run) until hitting `RecursionError` (swallowed by `except Exception: pass`), skipping `IMPROVEMENT_CONTROLLER.emergency_stop()`, `confirm.resolve(False)`, `audit_event(...)`, and `CallManager._reset_to_idle(...)`, and leaking `.tmp` files under WinError 5 contention.
  - **Fix:** Added thread-local re-entrancy guard `_estop_local` in `core/security_hub.py`, passed `_from_hub=True` into `CALL_MANAGER.emergency_stop()`, moved `trigger_emergency_stop()` outside `CallManager._lock` to prevent lock-order inversion, guarded `tmp.unlink` against `OSError` in `_save_perms()`, and added regression test `test_emergency_stop_non_recursive_and_no_tmp_leak` in `tests/test_audit_6_fixes.py`.
  - **Verified Impact:** `pytest tests` dropped from `31.86s` -> **`4.27s`** (`104 passed, 2 skipped, 240 subtests passed`), `tools/ayat_doctor.py --mode full` dropped from `36.13s` -> **`10.35s`**, and `REMAIN_TMP_AFTER_DOCTOR=0`.
- **Atomic-write temp files (`PASS` / Cleaned):** Deleted all `25` stale `config/permissions-*.tmp` files (plus `10` created during diagnostic runs); `config/permissions.json` verified valid (`13` boolean keys, `emergency_stop_active=False`).
- **Candidate build cleanup (`PASS` / Cleaned):** Removed 4 superseded candidate folders from both `dist\` and `build\` (`ayat-candidate-06uc2nwt`, `ayat-candidate-702wq0ux`, `ayat-candidate-xqh8xz80`, `ayat-candidate-z878q59z`), freeing **1,280.74 MB**. Kept `dist\AYAT` and `dist\ayat-candidate-of6u6vzq\AYAT`.
- **PyInstaller deprecation warning (noted):** Building via `evaluation\.venv\Scripts\pyinstaller.exe` with `uv` `site-packages` triggers PyInstaller's "Foreign Python environment" warning (becomes an error in PyInstaller 7.0). Long-term fix: create a clean single build venv matching production dependencies.

---

## 7. Actions Requiring User (`MANUAL REQUIRED`)

1. **Real-ear speech & Hindi/Urdu/Hinglish prosody:** Speak English, Hindi, Urdu, and Hinglish into the active mic, listen to AYAT's spoken response via speakers and `Headphones (BT-V09M)`, and verify warmth, pronunciation, pauses, and real-time interruption.
2. **Physical mic & Bluetooth edge cases:** Test quiet/loud speech, fan/TV background noise, device switching, mute/unmute, and Bluetooth headphone disconnect/reconnect.
3. **Webcam / screen-awareness permission:** Explicitly approve and test live camera capture if desired.
4. **External accounts / calling endpoints:** Configure optional credentials for Sarvam AI, Activepieces CE, RSSHub, LiveKit Server, or WSL Asterisk/Linphone (`1002`), and test real two-way phone calling on a physical mobile device.
5. **Extended stability soak:** Run AYAT continuously for `30m` / `2h` / `8h` under normal daily use to verify zero RAM leaks or audio dropouts.
