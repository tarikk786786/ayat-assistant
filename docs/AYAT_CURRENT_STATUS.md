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
