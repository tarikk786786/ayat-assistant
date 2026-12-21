# AYAT Master Test Report

**Repository**: `tarikk786786/ayat-assistant`  
**Unified Quality Gate**: `tools/ayat_doctor.py`

## Test Suites Executed
| Suite | Command | Result | Duration |
|---|---|---|---|
| P0 Regressions + Failure Injection + E2E Scenarios | `pytest tests/ -q` (`16` tests) | **VERIFIED WORKING** (`16 passed`) | `~0.9s` |
| Upgrade & PyQt6 Hub Suite | `python tools/test_ayat_upgrade.py` | **VERIFIED WORKING** (`ALL_AYAT_TESTS_PASSED`) | `~3.2s` |
| Priority Requirements Suite | `python tools/test_priority_requirements.py` | **VERIFIED WORKING** (`ALL_PRIORITY_REQUIREMENT_TESTS_PASSED`) | `~3.4s` |
| Static Bug & Security Lint | `ruff check core providers memory gui main.py --select F821,PLW0127,B006,E711,E712` | **VERIFIED WORKING** (`All checks passed!`) | `~0.15s` |
| 5-Run Cold-Start Local News Pipeline | `python -c "from main import _fetch_news_sync; ..."` (uv Python) | **VERIFIED WORKING** (`5/5` `ok=True`, Balasore/Odisha digest `4174–4784` chars) | `8.36s–15.13s` |
| Live `main.py` Startup (truststore SSL) | `python main.py` (uv Python, 12s live run) | **VERIFIED WORKING** (`HasExited=False`, zero `SSLCertVerificationError`) | `12s` |
