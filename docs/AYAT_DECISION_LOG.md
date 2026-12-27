# AYAT Decision Log

- **2026-12-21**: Injected `truststore.inject_into_ssl()` in `main.py` so `uv` Python 3.12 trusts Windows Root CAs without disabling TLS verification.
- **2026-12-21**: Replaced startup `actions.web_search._news` with `core/nearby_alerts.fetch_nearby_news_and_alerts` + SQLite cache fallback and `20s` timeout; cleared legacy `"top world news today"` from `memory/routines.json` and `core/briefing.py`.
- **2026-12-21**: Added `is_emergency_stopped()` in `core/security_hub.py` to fix inverted `is_permitted("emergency_stop_active")` checks across Activepieces, MCP, AwarenessMonitor, and MultiBrain.
- **2026-12-21**: Added `core/resource_governor.py` (Normal, Balanced, Low-Power, Critical-Memory modes) for Intel Core i5 3rd gen / 8 GB RAM hardware constraints.
- **2026-12-21 (Hub repair)**: Keep the existing PyQt6/one-brain architecture. Improve Hub layout and owner controls, bounded worker handling, explicit connection refresh, safe diagnostics, and runtime personality/briefing/proactive settings; preserve the prior legacy briefing opt-out and mirror intentional changes. Apply hardware profile to HUD animation and awareness interval without changing camera permission. Source selection is persisted and missing sources reported. Update only the intentional `main.py` protected hash after verifying the original digest. Do not claim Windows runtime or live provider success without evidence.
- **2026-12-21 (Life Intelligence)**: Replace generic idle check-ins with a locally ranked, sparse suggestion policy by default when existing proactive check-ins are enabled. Reuse existing scheduler, Live model, settings, permission system, plugin loader and nearby weather; preserve generic check-ins as an optional fallback. Add bounded explicit observations and an atomic deduplication ledger. Recheck context before dispatch and block tools during advisory turns. Stage Swiggy's official MCP endpoints unapproved; checkout stays manual pending OAuth and transaction-specific confirmation. Intentionally update only the changed main.py protected hash after checking the original. No new package or heavyweight agent framework.
- **2026-12-22 (Codex repair)**: Fix new tool dispatch emergency gates without adding a controller; only main.py protected digest intentionally changed after verifying all six originals. Use existing optional miniaudio decoder for Edge compressed speech, keep Kokoro lazy/reused, and stage Windows build candidates without destructive replacement. Windows CI must load native Qt and decoder dependencies. Preserve existing installation and user data; physical runtime and full authorization audit are separate acceptance gates.
- **2026-12-22 (internal reliability)**: Use persistent application data root, non-destructive allowlisted legacy migration, atomic config updates, fail-closed capture/dispatch checks, bounded STDIO request/response deadlines and manifest-limited data restoration. Backups are not a code deployment mechanism. Model-originated connector execution requests actual local confirmation. Scorecard reports measured evidence or unknown. No new mandatory production dependencies.

### 2026-12-22 — Adaptive policy inside existing brain
Keep one authoritative runtime. Add only deterministic latest-turn classification, conservative fallback eligibility/deadlines, no stale default cache, schema-aware existing tool calls, multilingual lexical recall, and native/fallback prompt accuracy guidance. Do not bolt on secondary autonomous frameworks or model weights. No claim of human cognition, hard network deadline, live model verification, or smaller installed executable until measured. Preserve explicit offline preference for existing users; never silently launch a local model or add paid-only providers to the automatic chain.

### 2026-12-22 — Native six-workspace dashboard
Preserve MainWindow, JarvisUI, backend signals, existing QPainter reactor/face choices, and the lazy 18-section Hub. Make primary navigation explicit, offer a TV focus layout with conversation still visible, prioritize controls at compact sizes, report permission/runtime state honestly, and suspend hidden animation. No new UI framework, image assets, service, or changes to protected controller files. UI tests run offscreen on Windows CI; physical display behavior remains unverified.

### 2026-12-22 — Native acceptance evidence and clean portable build gate
Use existing Windows CI for offline screenshot/layout regression and a bounded 180-switch soak. Capture real native widgets, not a mockup. Do not use the user's accounts or pretend physical equipment was available. Portable candidate checks are explicit and require a clean separate Windows checkout so the installed project and settings cannot be replaced. Avoid a large recurring hosted package job on the private repository because free CI allowance is unverified.

### 2026-12-22 — Human-style virtual connector journeys
Use disposable test accounts and mocked network replies for all provider contracts, actual local MCP JSON-RPC, the existing approval worker, real temporary SQLite/config persistence and native Qt controls in CI. Read-only authentication probes never prove send privileges; account linking still requires the user's credentials/grants. Stop unsafe blind message typing rather than pretend delivery. Require explicit approval for external gateway execution and bind successful idempotency keys to their payload. No new dependencies, models or framework.

### 2026-12-22 — Native owner connection management
Keep all connection controls in the existing native Hub, with external browser only for official setup/consent or manual personal WhatsApp linking. Use locally configured access tokens and existing services rather than a second agent or unofficial WhatsApp session. Read-only OAuth uses PKCE and a bounded loopback with state validation; no refresh token storage. Staged MCP servers require explicit trust, and remote tokens are scoped to registry entries in existing local config. Do not imply credentials are encrypted, automatic refresh, delivery, authenticated remote access or live Windows success.

### 2026-12-22 — Expanded virtual acceptance
Use a disposable source/data copy, actual offscreen Qt and authenticated local MCP servers while mocking external providers and upstream-update network checks. Do not use saved owner credentials. Only literal loopback MCP endpoints bypass environment proxy configuration; retain external host proxy and TLS behavior. Invalidate stale owner connection callbacks, recheck credentials/permission after verification, and select Connected Accounts by default. CI uses test-only dependencies; no new runtime packages or protected brain changes.

### Call lifecycle and idle work

Keep the existing CallManager as the single owner. Preserve mute and hold separately from transport state. Use cancellable one-shot timers only while waiting for pickup, connection or recovery. Let live dashboard events update the browser, with 30-second reconciliation on a healthy connection and two-second recovery checks otherwise. Reuse the existing proactive call policy. Move blocking ARI work off the voice event loop. Keep manual controls available and respect the outbound preference and emergency stop. The original six protected hashes were verified before updating the main.py digest. No new production packages, models or recurring server processes.

### Lightweight intelligence and responsiveness

Keep the existing controller, speech pipeline, Gemini Live and MultiBrain. Resolve only exact whole requests locally, after wake and security checks. Desktop shortcut replies outside PipelineEngine go to the log. PipelineEngine uses its existing speech output for completed inputs. Model output, injected alerts and partial transcripts cannot invoke the shortcut path. Treat an unmatched volume reading as unverified. Do not retry a failed local action through a model.

Choose remote model IDs from the public [OpenRouter](https://openrouter.ai/api/v1/models) and [NVIDIA](https://integrate.api.nvidia.com/v1/models) catalogs checked during development. Use the free Gemma 4 26B A4B route on OpenRouter, Gemma 3 4B for fast NVIDIA text, Gemma 3 12B for general NVIDIA text, and Nemotron 3 Nano Omni for NVIDIA images. Catalog entries can change. No credentials were used for catalog checks. No runtime discovery loop, weight download, paid-only automatic route or new package. Pipeline images require explicit vision routing. Keep only current-turn images and preserve textual history.

Refresh provider settings once per chain selection. Temporarily skip compatible HTTP endpoints for 15 seconds after gateway, connection or timeout failures. Reuse existing rate-limit, deadline and attempt controls. Preserve direct word matches above translated memory concepts and use recent ISO dates to break ties. Only the intentional main.py and providers/engine_pipeline.py digest changes were applied after checking the originals.

### Voice measurement and interruption recovery

Use a guided external Windows Core Audio meter check with human grades and no raw audio storage. Keep optional offline Whisper and eSpeak replay separate from production. Normalize sounddevice mono buffers and send the local cancellation boundary to the playback receiver. Only the pipeline integrity hash changed after the original hashes passed verification. Preserve model defaults, Gemini Live and echo thresholds pending physical trials.

### Multilingual benchmark and early interruptions

Use whole-command number words and conservative volume syntax. Permit strong distinct speech during echo calibration and retain consecutive-block confirmation. Store public English Stop clips with attribution, ignore private recordings, and keep evaluation dependencies separate. Retain existing recognition defaults because neither tested model demonstrated reliable multilingual recognition.

### Human speech provider comparison

Isolate provider benchmarking from the application. Use fixed, attributed public speech clips and the same reference texts for both services. Require explicit live mode and both credentials. Never transmit personal recordings through this runner. Keep the current recognition default until authenticated comparisons and representative command tests justify a change.

### 2026-12-22 — Voice responsiveness and Live TV
Preserve the same controller and native player. Prefer live conversational audio and existing neural speech, not a hidden robotic SAPI fallback. Bound stale mic audio, preserve confirmed interruption onset, offload device operations, cancel local generation and mark its response boundary; avoid background suggestions during a pending answer. A second utterance while STT is still occupied may be rejected with a retry notice rather than queued indefinitely. No new dependencies. Update only the intentional main.py and providers/engine_pipeline.py protected digests after verifying originals. Use IPTV-org India/worldwide and Free-TV's public/curated catalogues as remote data sources, not another Android TV player; load only on owner request, reuse the native Entertainment screen and existing HUD player. No live account, stream or physical device acceptance claim.

## Dashboard and merged voice pipeline

Use existing Qt controls and the existing command dispatcher. Quick commands populate the editor and require explicit submission. Keep the layout responsive without background polling. Exercise incomplete permission snapshots in native acceptance and fail the run on panel exceptions. Initialize optional pipeline handlers before any generated turn and retain the cancelled task in replay tests until cleanup finishes. Keep echo thresholds unchanged pending device measurements.

## Short interruptions and initial display

Use 100 Hz speech bands with a normalized waveform comparison to reject delayed speaker leakage. Two consecutive strong blocks can interrupt when the room estimate is reliable. Otherwise retain the three-block path. Reference samples remain in bounded playback history in memory. No new models, services or dependencies are required.

Defer policy imports, GPU and temperature probes to the second metrics update. The first sample still publishes basic gauges. Initialize the Control Center with the requested workspace, change filters atomically and support Ctrl+F within the panel.
