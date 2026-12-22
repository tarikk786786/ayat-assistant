# AYAT Current Status

- **Latest Verified Commit**: `bb74cdf` (plus permanent docs + `core/resource_governor.py`)
- **Executable**: `dist/AYAT/AYAT.exe` (`12.89 MB`)
- **Automated Regression Gates**: All passing (`pytest tests/`: 16 passed; `test_ayat_upgrade.py`: `ALL_AYAT_TESTS_PASSED`; `test_priority_requirements.py`: `ALL_PRIORITY_REQUIREMENT_TESTS_PASSED`; `ruff`: clean).
- **5-Run Cold-Start Local Awareness**: `5/5` passed (`8.36s–15.13s`, Balasore/Odisha local news & weather).
- **Remaining Blockers**: See `reports/AYAT_REMAINING_BLOCKERS.md`.

## AYAT Hub deep repair (2026-12-21, proposed branch)

Based on `aac54ee`. The 18-section native Hub has been refactored without a new AI engine or required package. Added searchable navigation, scrollable responsive pages, bounded workers and GUI-thread result handling, explicit live-session settings application, female Live voice selector, selected-city source controls, safe account/MCP actions and resource-policy integration. The visible memory gauge is explicitly system RAM; diagnostics additionally include AYAT process-tree usage. Local awareness reports missing/empty sources rather than claiming verified results.

Verification in a Linux source-audit workspace (not an installed Windows build):
- `python -m unittest discover -s tests -p test_ayat_hub_deep.py -v`: 8 passed, 2 Qt tests skipped (PyQt6 not installed).
- `tools/test_ayat_upgrade.py`: 7 backend groups passed, including all six protected brain hashes; blocked at the Qt frontend test.
- `tools/test_priority_requirements.py`: first 3 tests passed; blocked at Qt frontend test.
- System Doctor now returns diagnostics without crashing on missing optional dependency parents; quick gate remains non-passing (low disk warning and missing ruff).
- Full pytest and ruff unavailable in this environment. Real Windows UI layout, voice recognition/playback, authenticated connectors, LiveKit media, process resource performance, and packaging remain unverified. No claim of free/unlimited PSTN or verified mobile calling.
- Resource policy currently controls HUD animation and the awareness interval; it does not automatically grant/revoke camera permission or globally enforce every worker budget.

## Life Intelligence (2026-12-21, proposed branch)

- Existing idle routine and Live voice reused; contextual decisions prioritize reported needs, meal windows, bedtime, a later help request, support, and going-out/weather suggestions. Silence is preferred when no relevant event exists. User-configured quiet hours, emergency stop, busy/rest/space and current readiness are respected.
- Home & Companion exposes enabled flags, local meal/bedtime/quiet settings, cooldown, explicit observation tools and status. Temporary context is persisted locally; no raw voice or camera analysis is introduced. SQLite reservations prevent repeat offers across restarts; status "submitted to live session" does not prove spoken/heard.
- Official Swiggy endpoints can be staged as disabled/unapproved. OAuth/provider access and transaction-specific confirmation remain pending; manual checkout only. No purchase or external command is initiated by the proactive path.
- New unittest suite: 16 passed, including a 192-subcase guard matrix, concurrent reservation dedupe, context revalidation, weather permission/freshness, mocked exact main.py speech dispatch, and commerce blocking.
- Earlier Hub suite: 8 passed, 2 Qt tests skipped. Existing upgrade suite: 7 backend groups passed including 6/6 protected hashes; blocked at PyQt6 frontend. Priority suite: first 3 passed, then Qt blocked. Quick doctor still reports warning/missing Ruff. Full pytest and Ruff unavailable in Linux audit environment.
- Illustrative pure policy timing on this Linux host: 10,000 evaluations in 0.0560 s (~5.60 microseconds per evaluation); excludes DB I/O, voice and provider calls. This is not a Windows PC benchmark. Zero new mandatory packages; no new background service or model.
- Live Windows UI, actual microphone/speech, mobile pairing, Swiggy OAuth, and installed executable verification remain pending. This version implements a limited explicit-context decision policy, not full generalized human awareness or autonomous commerce.

## Codex root-cause repair (2026-12-22, proposed branch)

- Fixed the Kokoro/Edge adapter: reusable lazy Hindi pipeline, explicit Urdu routing, timeout, optional miniaudio compressed-audio decoding to 24 kHz mono PCM, and errors rather than silently returning empty or misdecoded MP3 data. Package detection is not evidence of speech quality.
- New shared fail-closed emergency check before native voice, action registry, and plugin registry dispatch. This prevents new dispatches, not cancellation of every already-running task or blanket per-action transactional authorization.
- Windows packaging now includes models and integrity metadata, reports full tree size, and stages fresh candidates rather than deleting an existing installation. Existing runtime path migration and installed Windows smoke testing remain pending.
- Windows CI now installs PyQt6 and miniaudio, explicitly imports them, and runs Hub tests.
- Local verification: six protected hashes intact, compile checks passed; 16 Life Intelligence tests, 8 backend Hub tests, 5 repair tests passed. One real MP3 decoder test and two Qt tests skipped due to unavailable packages. System Doctor status PASS but quick gate failed because Ruff is missing. Upgrade script passed seven backend groups; priority script passed three checks; both stopped at missing PyQt6. Full pytest unavailable locally. No physical device or live API verification claimed.

## Internal reliability repair (Codex phase 2, proposed)
- Bounded STDIO MCP handshake/read/write, real response completion without waiting for EOF, concurrent stderr drainage, worker cleanup, emergency stop for discovery. Real local persistent and intentionally stalled server subprocess tests.
- Atomic API token/camera preference updates; strict permission types, permission-aware screen/camera capture, emergency reset preserves prior mic/camera choices, pending approval cancellation and user confirmation for model-initiated external MCP/gateway actions.
- Mutable services use the executable-side data root; frozen startup copies allowlisted legacy state only when destination is missing, including committed SQLite WAL data. Existing installation is untouched; frozen runtime hardware smoke test remains required.
- Backup creation snapshots DBs, hashes exact archived bytes, uses unique names and rejects undeclared/duplicate/unknown archive entries. Restoration skips executable source, brain manifests and permissions, and skips credentials by default. Not a complete transactional multi-file restore; pre-restore recovery snapshot is retained.
- Hub Kokoro options are consumed by the actual pipeline; scorecard no longer invents quality ratings; OODA requires healthy brain, a valid backup and authorization before changing models.
- Local tests: 9 new internal regressions passed; 16 Life Intelligence, 8 Hub backend and 5 prior repair tests passed. Optional decoder/Qt not available locally; Windows CI is required. System Doctor status PASS, quick gate blocked by unavailable Ruff locally. No live account or physical-device claims.

## Adaptive intelligence (Codex phase 3, proposed)
- Existing MultiBrain adapter routes from the latest user turn (including Hindi/Urdu/Hinglish keywords), not old history. Greeting requests have smaller retry budgets; callers' remaining timeout is respected between attempts. Network/client or SDK internal timeouts are not a hard wall-clock cancellation guarantee.
- Default text routes skip paid-only-labelled connectors and unrequested Ollama; existing explicit offline preference remains available. A provider labelled free/local may still impose quotas or charges under its account terms; no new provider or account was added.
- Model requests now include tool argument schemas. Fresh, image and tool requests bypass response caching; ordinary adapter calls also default to no cache. Preferred provider cooldown is honored. Images cannot silently reach the text-only Gemini adapter or non-vision fallback; unsupported/missing or excess image payloads fail explicitly. Selected models still need real multimodal capability verification.
- Native live prompt and shared fallback policy reinforce source-aware answers, current-data tools, honest action status, clarification and emotional/context sensitivity. This is policy guidance, not a guarantee of model compliance or independent factual verification.
- Existing memory recall preserves Hindi/Urdu combining marks, removes common query filler, and prioritizes exact keywords over weak matches; no embedding model or extra storage.
- Local adaptive tests: 9 passed, including multilingual routing and recall, current-turn selection, cache, vision payload, retry budget, and tool schemas. Prior internal 9 and Life Intelligence 16 tests passed again. No UI source, new dependencies, protected brain files, or background processes added. Real Windows voice, image providers and factual accuracy still require live tests.

## Native dashboard workspace pass (Codex phase 4, proposed)
- Six native workspace entry points (Companion, Mission, Knowledge, Connections, Security, System) map every existing Hub section exactly once. The same lazy Hub and backend operations are reused; all sections are reachable from the "All workspaces" selector. Searches stay within the selected workspace and show an explicit empty state.
- TV focus mode uses the existing fullscreen window and reactor, hides secondary system panels, and preserves command input/chat. Small windows prioritize the core, gauges and task list; lower-priority Windows tiles are hidden when space is tight, without changing saved appearance settings. Existing F11 and compact mode remain accessible.
- Visible microphone status uses the backend permission snapshot and latest runtime state rather than claiming connection from config. Muting/unmuting does not fabricate a LISTENING transition. Text entered before dispatch is wired is retained. Hidden HUD animation timer pauses; app/task polling skips invisible panels. Configuration status is not proof of a live provider connection.
- No changes to main.py, protected brain files, dependencies, or binary assets. Existing QPainter renderer is retained, not a new hardware OpenGL viewport. Physical Windows/DPI/TV and microphone listening quality still require actual PC verification.

## Native visual acceptance and candidate verification (Codex phase 5)
- Windows CI run 51074603097 passed the native screenshot test. Four actual widget sizes matched 820×580, 980×700, 1280×720 and 1920×1080, with no detected geometry/routing issues. Six workspace captures and TV focus capture accompany the four dashboard screens (11 PNGs plus JSON).
- Offline Qt-only window creation took 200.6 ms on the CI runner (startup workers mocked). 180 section switches in 4.176 s; RSS 98.29 to 105.82 MiB while exercising lazy sections. This is not a leak proof or end-to-end runtime/PC resource benchmark.
- Build tool uses the invoking Python's PyInstaller rather than requiring a specific Antigravity venv. It emits the exact candidate location and launcher/folder bytes, preserves existing installs, and does not implicitly download model weights.
- New `tools/candidate_acceptance.py` inspects a clean portable candidate for six protected bundled sources and known private-runtime filenames, measures size, and optionally launches the clean first-run setup window on a real Windows desktop. Three local inspection/selection tests passed. No actual frozen candidate has been built or launched on the owner's computer.
- Physical microphone, headphones, conversation accuracy and actual TV scaling remain pending; the desktop evidence is offline, not production acceptance. Artifact retention is seven days.
- Subsequent visual review of the initial offscreen PNGs identified missing font glyphs and white form backgrounds. Fixed scoped dark native Hub styling and changed the visual check to use the real Windows Qt platform and test ASCII coverage. Run 51075481787 passed 87 tests, 219 subtests, and verified readable Bahnschrift/Cascadia Mono with 157 font families, 180 section switches in 2.981 s, RSS 158.30→164.88 MiB (native Qt only), 0 detected issues. Native runner screen limits capped 1280×720 and 1920×1080 requests to approximately 1028×720 and 1028×749; actual large-screen acceptance remains pending. The original offscreen run is not visual-quality evidence. Workspace buttons now reserve a 30-pixel click target, and screenshot filenames identify actual resolution if the OS caps it.

## Virtual user and integration acceptance (Codex phase 6, proposed)
- Nine read-only verification probes: Gemini, GitHub, Telegram, TMDB, Gmail, Calendar, Outlook, WhatsApp Business account and Meta identity. Successful responses require provider-specific JSON; HTTP 200 alone no longer proves a connection. Calendar and Gmail are separately checked even though they share a token. WhatsApp Cloud requires a business account ID; Graph identity is not evidence of Instagram/Facebook posting permission. No automatic OAuth grant, token refresh or send delivery test is implied.
- Connected Accounts uses provider names, masked credential entry and a business account ID field. Verification is asynchronous and does not expose account data or raw tokens. Revocation removes the local credential only.
- Mock provider contracts, actual temporary config/SQLite, actual STDIO MCP subprocess and real assistant-tool confirmation/worker are exercised. Gateway external calls require explicit approval; reused successful idempotency keys reject different payloads. Emergency stop blocks public API calls, including cached results.
- Unsafe unverified desktop messaging was disabled, including fallback to blind WhatsApp keystrokes. Use an approved provider connector, functioning verified WhatsApp driver, or manual send. This is intentional loss of unsafe fallback, not a claim of replacement delivery.
- Local virtual suite: five tests passed (including nine provider subtests and six platform subtests); one Qt test skipped locally, included in Windows CI. All six protected brain files intact. No personal account accessed, no real message sent, no provider authentication or physical audio/vision verified.
