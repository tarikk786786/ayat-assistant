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

## Native connection management (Codex phase 7, proposed)
- Existing Connections workspace now hosts provider-specific setup, masked token save/verify/disconnect, official personal WhatsApp manual linking shortcut, WhatsApp Business account ID, and browser-consent Google/Outlook desktop OAuth (PKCE, random state, bounded loopback, cancellation). Access token only: no automatic refresh, direct personal WhatsApp driver, or implied send permission.
- Infrastructure forms manage Activepieces, RSSHub, LiveKit, Vercel and seven existing model provider keys. GitHub/Vercel and MultiBrain consume the local keys first; legacy environment fallbacks remain. Service status distinguishes model-list verification, configuration and actual MCP discovery from real send/call/voice/media verification.
- Custom MCP registrations are staged unapproved, with explicit approval/disable/remove and optional remote bearer credential in existing config storage. Changed registration endpoints clear old bearer credentials; Activepieces discovery honors disabled/unapproved existing registrations. Public API search exposes per-entry approve/revoke. No new required package or controller.
- 57 local unittest tests passed, five skipped (Qt and optional decoder not available), including two real loopback OAuth flows against mocked HTTPS token exchange, actual local config/registry, provider key routing, and existing virtual journeys. All six protected hashes match. Doctor diagnostics PASS; quick gate unavailable because Ruff is not installed. Windows UI and genuine OAuth/provider credentials remain unverified. See [connection setup](AYAT_CONNECTIONS.md).

## Expanded virtual acceptance (2026-12-22, proposed branch)
- Full offline regression: 118 tests and 242 subtests passed, no skips or failures, 4.77 s on the Linux QA host. Includes 1,512 life-policy combinations, real Qt interactions, actual local MCP subprocess and authenticated HTTP/SSE transports, and simulated provider/OAuth responses. Critical Ruff checks and System Doctor security checks passed; all six protected brain hashes intact.
- Native offscreen Qt: 15 screenshots, six workspaces, four sizes (820×580, 980×700, 1280×720, 1920×1080), 180 section switches in 2.723 s, zero layout issues reported. Widget creation 186.1 ms; process RSS 129.45 to 129.84 MiB during switching. These are isolated Linux UI measurements, not Windows full-runtime benchmarks.
- Fixed loopback MCP routing through machine proxy, sanitized remote error audit details, and prevented stale connection-verification results after owner disconnect/reconfiguration. Default Connections opens Connected Accounts. No new mandatory runtime dependencies.
- Quick Doctor warns about sandbox disk space (4.55 GB free). Five dependency warnings in regression run. Live provider accounts, microphone/speaker/camera, Windows hardware and installed executable still require owner-side verification. See [virtual acceptance evidence](AYAT_VIRTUAL_ACCEPTANCE.md).

## Call reliability update based on f9246a6

Mute and hold survive reconnect. A pending call has a one-shot timeout. A busy call request returns before ARI dialing. The desktop mic callback ignores input during the phone session. Browser audio uses call-specific tokens and discards old session frames. A configured ntfy route can receive an unanswered alert once. The voice tool uses proactive policy and reports a requested call separately from delivery.

Verification on Linux with isolated settings and offscreen Qt included AYAT Doctor full (118 tests passed, 242 subtests passed, five warnings, upgrade and priority scripts and critical lint passed), Doctor security, and 12 additional calling, loopback and failure tests. Chromium with a simulated microphone exercised answer, decline, audio in both directions, mute through hold and reconnect, hang-up and browser initiation. The idle browser issued only its initial state request during a six-second connected sample.

No Windows build, human listening, real PBX registration, mobile carrier call, live push delivery or locked-screen phone ringing was verified. Test with an actual paired device before relying on alerts. The browser can be suspended in the background.

## Lightweight intelligence update based on 964bceb

Exact English, Hinglish, Hindi and Urdu phrases for time, date, weekday, volume and five named applications can run without an LLM. Try “kitne baje hain?”, “आज कौन सा दिन है?”, “والیوم کتنا ہے؟” or “open calculator”. The shortcuts support specific phrases. Other requests continue through the existing assistant. Pipeline speech uses completed transcriptions. Typed shortcuts outside the pipeline return a log reply. Native Gemini Live speech continues through Gemini.

The memory search now matches eight everyday concepts across scripts. Updated remote model defaults, input-aware image routing, provider cooldowns and checks for simple declared tool fields are covered by offline tests. Select vision routing for MultiBrain pipeline images. A configured route does not guarantee connectivity, quota or free access.

Linux QA with isolated settings and offscreen Qt passed AYAT Doctor full (172 tests, 242 subtests, five warnings, upgrade and priority scripts, critical lint), Doctor security and 12 additional calling tests. The desktop controller and real action registry handled a simulated volume change to zero and blocked commands during sleep, emergency stop and an advisory session.

For “kitne baje hain?” the desktop text handler through an in-memory log took 3.68 ms on first invocation after import, then 0.023 ms median and 0.063 ms p95 across 1,000 warm invocations. Fast chain selection with empty settings took one configuration read, down from five on 964bceb. These isolated measurements exclude app startup, GUI rendering, network, transcription and speech. The release still needs physical Windows device and live account testing. No executable was rebuilt.

## Voice measurement candidate based on 6ba49ca

The [synthetic speech replay](../reports/AYAT_VOICE_REPLAY.md) exposed a microphone shape error and lost follow-up audio after pipeline cancellation. Both were corrected. Interruption detection was 7/16 overall and 7/8 after at least 1.28 seconds. No false stops occurred in eight silent or echo-only controls. Short early interruptions remain unreliable. Exact local command matches were 2/15 with Tiny and 4/15 with Base on generated voices. No Windows, live cloud or human voice result is claimed. Follow the [Windows check](AYAT_VOICE_CHECK.md) before choosing a new model or changing echo thresholds.

Linux checks passed AYAT Doctor full (185 tests, 242 subtests, five warnings, upgrade, priority and lint), Doctor security and 14 separate call and voice checks. One hardware-only check was deselected. A second candidate interruption replay matched the first.

## Multilingual voice benchmark

The [voice benchmark](../reports/AYAT_VOICE_BENCHMARK.md) covers 240 written cases and 128 human Stop replays. The updated parser matched all written cases. Interruptions improved from 31 to 54 detections. Multilingual synthetic recognition and simultaneous echo and noise remain weak. Doctor full passed 457 tests and 242 subtests with five warnings. Doctor security passed. Windows hardware and live provider testing remain pending.

## Provider comparison kit

The [public speech kit](../evaluation/multilingual/README.md) includes 12 human clips and local Whisper Base results. API format tests used mock responses. Groq and Sarvam credentials were unavailable and no live comparison was performed. Doctor full passed on rerun (460 tests, 242 subtests, five warnings) after an initial priority check failure. The isolated priority check and security checks passed.

## Voice responsiveness and native Live TV (2026-12-22, proposed)
- Voice fixes: thread-safe interruption, preserve three echo-confirmed incoming PCM frames, drop stale/overflowed mic frames (8-block queue, 750 ms age cap), recheck consent at send, 5-second realtime send timeout, explicit native interruption handling, 50 ms playback writes, device buffer abort/restart, off-loop audio device probes/open/write/close, deduplicated speaking-state signals. Pipeline STT runs as a bounded independent asynchronous job with an explicit interruption boundary; if recognition is still busy, an overlapping utterance may require repetition. Removed automatic SAPI fallback, kept neural voice/text fallback, bounded fallback concurrency and synthesis. Missing PortAudio no longer breaks the voice settings page. Prompt favors short, ordinary context-sensitive Hindustani exchanges rather than repeated greetings/endearments and tool narration.
- Live TV: user-triggered IPTV-org India/worldwide and Free-TV curated playlists in the existing Movies & Entertainment section; TV mode exposes Channels. Existing Qt Multimedia HUD surface, initially muted, no automatic browser launch on stream failure. On-demand bounded catalogue retrieval, search/filter, deduplication, explicit playback, no API key, no new dependency or bundled playlists. Public listing does not prove rights, region availability or stream reliability; only watch authorized streams. No Android app was embedded.
- Offline regression: 129 tests and 242 subtests passed (including seven dedicated voice tests and four TV tests); five SDK dependency warnings; native layout acceptance passed at four requested dashboard sizes, six workspaces and 16 screenshots including TV channels, 180 switches in 3.545 seconds, RSS 129.85 to 130.67 MiB. Physical sound, natural prosody, live provider/stream playback and installed Windows EXE remain unverified; QA host lacks PortAudio and actual speakers. The measured UI test excludes runtime workers.

## Desktop dashboard verification after integrating c1cb827

The dashboard offers four editable commands when the task list is empty. Drafts are preserved. The compact layout uses two columns and prioritizes the Escape shortcut. The conversation guide disappears on the first log entry. Missing permission values cannot be toggled into an enabled state.

Linux offscreen Qt passed four sizes from 820×580 to 1920×1080, 16 captures and 180 section switches. The window appeared in 783 ms in one isolated run with boot and provider work mocked. This measures widget construction and display only. Doctor full passed 477 tests, 242 subtests, upgrade, priority and lint with five warnings. Doctor security passed. Another 38 offline checks passed with four live or hardware checks excluded.

Recorded overlap replay detected 54 of 128 stops with a median trigger delay of 305 ms among detections. Eight negative controls had no false stops and playback recovered. Short interruptions remain unreliable. No microphone, Windows binary, carrier call or cloud provider was verified in this run.

## Responsiveness follow-up to 4715415

Recorded interruption replay improved from 54/128 to 120/128, including 61/64 validation attempts. Median trigger delay among detections changed from 305 to 265 ms. No false stops occurred across 50 controls. Next-turn recovery passed. Seven misses involved both noise and echo and one involved echo alone.

Linux offscreen Qt passed four layout sizes and 180 section switches. Across five isolated runs per version the median time from window construction through the initial event pump changed from 510.3 to 360.3 ms. Boot workers and provider calls were disabled. Doctor full passed 478 tests and 242 subtests with five warnings. Upgrade, priority, lint and security checks passed. No Windows hardware or end-to-end call test was performed.
