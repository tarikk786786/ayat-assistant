# AYAT Assistant — Test Report

1. `python.exe tools/test_priority_requirements.py` -> **PASS** (`ALL_PRIORITY_REQUIREMENT_TESTS_PASSED`: 8/8).
2. `python.exe tools/test_p0_fixes.py` -> **PASS** (`ALL_P0_TESTS_PASSED`: P0.1, P0.2, P0.4, P0.5).
3. `python.exe tools/test_human_qa_and_screenshots.py` -> **PASS**:
   - `GUI_SOAK_OK`: lazy `AyatControlCenter` init = `715.1 ms` (native Windows QPA, `255.0 ms` offscreen; down from `3,803.6 ms`), `25 x 18 = 450` tab switches + resize/hide/show cycles in `1.40 s` (~`3.1 ms/tab`), `rss_start=137.7 MB`, `rss_end=157.2 MB` (`+19.5 MB` across lazy-building all 18 tabs).
   - `PLAYWRIGHT_WEB_OK`: `http://127.0.0.1:8000/login` rendered in headless Chromium (`title='AYAT — Made by TARIK'`).
   - Screenshots verified visually: `ayat_hub_home.png`, `ayat_hub_calling.png`, `ayat_hub_nearby.png`, `ayat_hub_brain.png`, `web_login.png`.
4. `python.exe tools/test_realistic_workflows.py` -> **PASS** (`ALL_REALISTIC_WORKFLOW_TESTS_PASSED`: 8/8).
5. `python.exe tools/test_multi_brain.py` -> **PASS** (`ALL_MULTI_BRAIN_TESTS_PASSED`).
6. `python.exe tools/test_calling_system.py` -> **PASS** (`ALL_CALLING_TESTS_PASSED`).
7. `python.exe tools/test_ayat_upgrade.py` -> **PASS** (`ALL_AYAT_TESTS_PASSED`).
8. `evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --all --report --dashboard` -> **683 passed, 0 failed, 317 not tested** (`PARTIAL (Deterministic Gates Only)`), **20/20 E2E workflows passed**.
9. `python.exe tools/test_window_control.py` -> **3 FAILED** (`minimize`, pretended monitor 2 position & size).
10. Live Desktop Process (`C:\Users\tarik\Desktop\AYAT.lnk` -> `pythonw.exe`, `PID=13360`): `idle_cpu = 0.10%` (< 5% target), `rss_mb = 243.1 MB`, `http://127.0.0.1:8000/login` & `http://localhost:8000/login` -> **HTTP 200**.
