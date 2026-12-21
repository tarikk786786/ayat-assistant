# AYAT Current Status

- **Latest Verified Commit**: `bb74cdf` (plus permanent docs + `core/resource_governor.py`)
- **Executable**: `dist/AYAT/AYAT.exe` (`12.89 MB`)
- **Automated Regression Gates**: All passing (`pytest tests/`: 16 passed; `test_ayat_upgrade.py`: `ALL_AYAT_TESTS_PASSED`; `test_priority_requirements.py`: `ALL_PRIORITY_REQUIREMENT_TESTS_PASSED`; `ruff`: clean).
- **5-Run Cold-Start Local Awareness**: `5/5` passed (`8.36s–15.13s`, Balasore/Odisha local news & weather).
- **Remaining Blockers**: See `reports/AYAT_REMAINING_BLOCKERS.md`.
