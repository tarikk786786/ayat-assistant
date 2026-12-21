# AYAT Project Audit

## Summary
- **Repository**: `tarikk786786/ayat-assistant` (`ayat-upgrade` / `main`)
- **Architecture**: Single authoritative Python backend (`main.py`, `core/`, `dashboard/server.py`) + native PyQt6 desktop UI (`gui/`) + mobile/browser PWA (`dashboard/static/app.html`) + self-hosted Asterisk AudioSocket/ARI bridge (`core/asterisk_bridge.py`).
- **Critical Defects Found & Fixed in This Pass**:
  1. `dashboard/server.py` (`_ensure_network_access` Linux branch): `F821` undefined variable `port` (9 occurrences) fixed to iterate `for port in ports:`.
  2. `core/screenview.py`: Removed redundant `PLW0127` self-assignment (`rows = rows`).
  3. `dashboard/static/app.html`: Fixed missing `call_state` WebSocket handler, Speaker/Earpiece toggle killing playback, mic sink feedback risk, and upgraded to full-screen phone call UI with ringtones and live captions.
  4. `core/asterisk_bridge.py` & `core/ntfy_notifier.py`: Added Asterisk AudioSocket (`127.0.0.1:9092`), ARI client, Linphone `1001`/`1002` config generator, and automatic `ntfy` fallback.
  5. `tools/test_asterisk_bridge.py`: Fixed `save_api_keys` dict call bug and `AudioSocketServer.stop()` `CancelledError` handling.
- **Ruff Check (`F821,PLW0127`)**: `All checks passed!` (0 remaining).
