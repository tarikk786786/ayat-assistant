# AYAT Assistant — Test Report

1. `python.exe tools/test_p0_fixes.py` -> **PASS** (`ALL_P0_TESTS_PASSED`: P0.1, P0.2, P0.4, P0.5).
2. `python.exe tools/test_realistic_workflows.py` -> **PASS** (`ALL_REALISTIC_WORKFLOW_TESTS_PASSED`: 8/8 workflows including multi-resolution PyQt6 offscreen 860x600, 1280x720, 1920x1080).
3. `evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --all --report --dashboard` -> **683 passed, 0 failed, 317 not tested** (total 1,000); **20/20 E2E workflows passed** (`PARTIAL (Deterministic Gates Only)`).
4. `python.exe tools/test_multi_brain.py` -> **PASS** (`ALL_MULTI_BRAIN_TESTS_PASSED`).
5. `python.exe tools/test_api_hub.py` -> **PASS** (`ALL_API_HUB_TESTS_PASSED`).
6. `python.exe tools/test_ayat_upgrade.py` -> **PASS** (`ALL_AYAT_TESTS_PASSED`).
7. `python.exe tools/test_calling_system.py` -> **PASS** (`ALL_CALLING_TESTS_PASSED`).
8. `python.exe tools/test_window_control.py` -> **3 FAILED** (`minimize`, pretended monitor 2 position & size).
