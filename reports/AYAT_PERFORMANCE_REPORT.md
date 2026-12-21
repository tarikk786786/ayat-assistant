# AYAT Performance Report

Measured on Windows 11 (`evaluation\.venv` + `dist\AYAT\AYAT.exe`):

| Metric | Observed Value | Source |
|---|---|---|
| `AYAT.exe` executable size | `12.84 MB` | `build_windows_exe.py` |
| `AYAT.exe` 6s smoke-test RAM | `47.29 MB` | `Get-Process` `WorkingSet64` |
| System Doctor idle RAM (Python) | `53.3 MB` | `core.system_diagnostics.run_system_doctor()` |
| System Doctor idle CPU % | `0.0%` | `core.system_diagnostics.run_system_doctor()` |
| Disk free / App storage | `427.91 GB` free / `249.01 MB` app | `core.system_diagnostics.run_system_doctor()` |
| MultiBrain Gemini `fast` live latency | `3127.9 ms` | `chat_with_fallback(..., use_cache=False)` |
| P0 regression suite runtime | `0.17 s` (7 tests) | `pytest tests/test_prod_readiness_regressions.py` |
