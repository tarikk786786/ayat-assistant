# AYAT virtual acceptance evidence — 2026-12-22

Scope: isolated Linux QA copy, existing native PyQt6 widgets, temporary databases/config, disposable credentials, actual local MCP servers, simulated external services. No owner account was linked, accessed or used to send a message.

| Gate | Measured result |
| --- | --- |
| Regression | 118 tests + 242 subtests passed; 0 failures/skips; 4.77 seconds |
| Life context policy | 1,512 combinations within the regression suite |
| Native layout | Six workspaces; four display sizes; 15 screenshots; zero reported geometry issues |
| Native switching | 180 section switches in 2.723 seconds |
| Isolated UI creation | 186.1 ms |
| Isolated UI RSS soak | 129.45 → 129.84 MiB |
| Critical Ruff lint | Passed |
| System Doctor security | Passed; protected brain hashes 6/6 |
| System Doctor quick | Warning: QA host disk free 4.55 GB |
| Runtime dependencies added | None |

## Human-style and integration checks

- Actual Qt input and click handling, account selection, save/test/disconnect and stale in-flight callback handling. WhatsApp Business uses token and Business Account ID; personal WhatsApp remains manual.
- Simulated external API provider responses, OAuth authorization-code/PKCE loopback and mocked token exchange, missing/invalid credentials, authentication failures and permission controls. Simulated responses are not live authorization or delivery evidence.
- Real STDIO MCP persistence/deadline tests plus actual authenticated Streamable HTTP and SSE localhost servers: incorrect bearer token, discovery, trust/approval, invocation, error response, emergency/disabled blocking and credential removal.
- Protected controller integrity, speech decoding, persistence, approval and previous repair regression tests.
- External upstream-update checks in legacy tests are mocked; no live network or package audit is implied by those tests.

## Reproduce

Use the existing project test environment or a separate test-only environment with pytest, Ruff, PyQt6, miniaudio, MCP SDK, HTTPX and Uvicorn. Use a disposable project copy without personal configuration, secrets, or state. From the repository root on Linux:

```sh
export QT_QPA_PLATFORM=offscreen
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
python -m pytest tests/ tools/test_ayat_upgrade.py tools/test_priority_requirements.py -q --junitxml=qa-results.xml
python -m ruff check --select F821,PLW0127,B006,E711,E712 .
python tools/native_acceptance.py --help
```

Run native_acceptance with a disposable output directory; the Windows CI workflow uses its exact invocation and publishes screenshot evidence. The test machine used pytest 9.2.0, Ruff 0.17.8, PyQt6 6.12.2, miniaudio 1.73 and MCP 1.29.0. Five dependency compatibility warnings were emitted in the regression run.

## Not yet verified

Physical Windows UI and packaged EXE, real microphone/voice quality/camera, phone pairing, real external OAuth consent and account permissions, live external MCP servers, real message sending and receiving, and full-runtime Windows resource measurements. The isolated UI timing and RSS exclude runtime startup workers. No claim of end-to-end production readiness or reduced installed EXE size.

### Live responsiveness follow-up
The owner's screenshot shows configured Gemini Live and 86% system RAM (not AYAT process RAM). The repair batches transcript paints, moves slow system telemetry off the UI thread, limits silent model/speech streams and tool loops, distinguishes keepalive from conversational progress, and skips tool schemas for strictly social turns in the alternate pipeline. Startup news remains visible but is not spoken by default; keyword matches do not establish emergency alerts. Gemini Live room filtering defaults to off for direct interaction, and saved preferences remain editable under AYAT Hub → Voice & Communication. Existing explicit settings are preserved.

Validation: 135 tests and 242 subtests passed; targeted Ruff checks and protected brain integrity passed. Native offline Qt test: four window sizes, six workspaces, 16 screenshot checks, 180 workspace switches in 3.109 seconds; process RSS 129.2 to 130.09 MiB, no reported geometry issues. These are Linux sandbox measurements, not Windows or physical speech benchmarks. The configured Gemini account, actual mic, Bluetooth output, and audible quality must be tested on the owner's PC.
