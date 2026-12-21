# Test Results (Observed)

| Suite | Command | Result | Scope / Notes |
|---|---|---|---|
| `tools/test_api_hub.py` | `python tools/test_api_hub.py` | PASS (`EXIT=0`) | FTS5 search, OpenAPI parser, SSRF guard, live GitHub discovery |
| `tools/test_asterisk_bridge.py` | `python tools/test_asterisk_bridge.py` | PASS (`EXIT=0`) | AudioSocket framing, resampling, TCP loopback, config gen, mocked ARI->ntfy fallback |
| `tools/test_ayat_upgrade.py` | `python tools/test_ayat_upgrade.py` | PASS (`EXIT=0`) | Brain integrity (6/6), security, backup, knowledge, voice guard, OODA, 18/18 UI tabs |
| `tools/test_calling_system.py` | `python tools/test_calling_system.py` | PASS (`EXIT=0`) | CallManager 11 states, tokens, `/ws/call-audio`, 60s 48k/44.1k resampling |
| `tools/test_multi_brain.py` | `python tools/test_multi_brain.py` | PASS (`EXIT=0`) | 9-provider brain, key rotation, live Gemini + cache |
| `tools/test_p0_fixes.py` | `python tools/test_p0_fixes.py` | PASS (`EXIT=0`) | P0.1, P0.2, P0.4, P0.5 |
| `tools/test_priority_requirements.py` | `python tools/test_priority_requirements.py` | PASS (`EXIT=0`) | Non-recursive fallback, cache isolation, lazy UI, 24h scheduler |
| `tools/test_realistic_workflows.py` | `python tools/test_realistic_workflows.py` | PASS (`EXIT=0`) | Personality, nearby news, memory, routing, calling, multi-res UI |
| `tools/test_window_control.py` | `python tools/test_window_control.py` | PASS (`EXIT=0`) | Win32 window control, multi-monitor, confirmations |
| `ruff check . --select F821,PLW0127` | `ruff check . --select F821,PLW0127` | PASS (`0` errors) | Fixed 9 `F821` in `dashboard/server.py` and 1 `PLW0127` in `core/screenview.py` |
