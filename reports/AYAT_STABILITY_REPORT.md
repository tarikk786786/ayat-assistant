# AYAT Stability Report

- **Stability Check (`tools/ayat_doctor.py --mode stability --duration 5`)**:
  - Duration: `5.06 s`
  - Iterations: `20` SQLite awareness queries
  - RAM start / end / delta: `19.5 MB` -> `25.71 MB` (`+6.21 MB`)
- **Consecutive Full Regression Cycles**: `3/3` consecutive runs passed (`pytest`, `test_ayat_upgrade.py`, `test_priority_requirements.py`, `ruff`).
- **Cold-Start Local Awareness Cycles**: `5/5` consecutive cold-start `_fetch_news_sync()` runs succeeded (`8.36 s`–`15.13 s`, `4174–4784` chars).
- **Extended 15m/1h/8h/24h runs**: Not executed in this interactive session; `tools/ayat_doctor.py --mode stability --duration <seconds>` is wired for unbounded/scheduled soak runs.
