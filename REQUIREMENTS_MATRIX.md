# Requirements Verification Matrix

| Requirement | Implementation Location | Test Performed | Actual Result | Status |
|---|---|---|---|---|
| Single Authoritative Backend & PyQt6 UI | `main.py`, `gui/window.py`, `gui/ayat_hub.py` | `test_ayat_upgrade.py`, `test_priority_requirements.py` | 18/18 Hub tabs lazy-loaded & navigated | PASS |
| Multi-Provider AI Brain & Non-Recursive Failover | `core/multi_brain.py`, `core/gemini.py` | `test_multi_brain.py`, `test_priority_requirements.py` | 9-provider routing, SHA-256 cache, failover verified | PASS |
| In-App Full-Duplex Web Calling (HTTPS/WSS) | `dashboard/server.py`, `dashboard/static/app.html`, `core/call_manager.py` | `test_calling_system.py`, live HTTPS `8001` check | `ALL_CALLING_TESTS_PASSED`, `HTTPS /login` = 200 | PASS |
| Asterisk AudioSocket + ARI + ntfy Fallback | `core/asterisk_bridge.py`, `core/ntfy_notifier.py` | `test_asterisk_bridge.py`, live port `9092` check | `ALL_ASTERISK_BRIDGE_TESTS_PASSED`, `9092` LISTENING | PASS |
| Asterisk PBX + Linphone Real Phone Call | `config/asterisk/install_asterisk_wsl.sh` | Checked WSL2 Ubuntu | Asterisk not yet installed in WSL2; real phone SIP untested | BLOCKED (Manual WSL2 install + phone app) |
| Windows Control & Multi-Monitor | `core/screenact.py`, `core/computer_control.py` | `test_window_control.py` | All window/monitor/confirmation checks passed | PASS |
| API Discovery Hub & OODA Loop | `core/api_hub.py`, `core/continuous_discovery.py` | `test_api_hub.py`, `test_ayat_upgrade.py` | Live GitHub discovery + OODA cycle passed | PASS |
| Production Windows EXE (Secret-Free) | `build_windows_exe.py`, `dist/AYAT/AYAT.exe` | Built & launched `dist/AYAT/AYAT.exe` | Launched (`PID 31676`, `97.8 MB` RAM), `0` secrets, clean stop | PASS |
