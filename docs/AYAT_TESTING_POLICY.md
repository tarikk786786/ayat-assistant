# AYAT Testing Policy

- Unified CLI gate: `python tools/ayat_doctor.py --mode <quick|full|integration|security|perf|voice|windows|stability>`
- Required checks before release/commit:
  1. `pytest tests/ -q` (`test_prod_readiness_regressions.py`, `test_qa_failure_injection.py`, `test_e2e_scenarios.py`)
  2. `python tools/test_ayat_upgrade.py`
  3. `python tools/test_priority_requirements.py`
  4. `ruff check core providers memory gui main.py --select F821,PLW0127,B006,E711,E712`
  5. `build_windows_exe.py` + `AYAT.exe` smoke test when packaging
- Never mark mocked or HTTP-200-only checks as live verified.
- Keep dev/test packages in `evaluation/.venv`, separate from production `dist/AYAT/AYAT.exe`.
