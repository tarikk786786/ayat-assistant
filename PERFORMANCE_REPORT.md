# Performance Report (Measured)

| Metric | Measurement | Notes |
|---|---|---|
| Cold Module Import (`ui`, `multi_brain`, `call_manager`, `asterisk_bridge`, `server`) | `1.661 s` | Measured via `subprocess.run` on Python 3.12 |
| Live Desktop App (`pythonw.exe`, PID `5972`) | `269.3 MB` RSS, `52` threads | Running full GUI + Gemini Live + Dashboard + AudioSocket |
| Production EXE (`dist/AYAT/AYAT.exe`, PID `31676`) | `97.8 MB` RAM, `28` threads | Clean startup without console window |
| `AYAT.exe` Binary Size | `23.66 MB` | PyInstaller `--onedir --windowed` |
| `dist/AYAT` Total Folder Size | `434.03 MB` | Excludes `pytest`, `deepeval`, `ruff`, `coverage`, `matplotlib`, `plotly` |
| Multi-Brain Live Call (`gemini`, `test_multi_brain.py`) | `2947.1 ms` | Subsequent identical prompt served from cache |
| Live GitHub API Discovery (`test_api_hub.py`) | `1442.5 ms` | Discovered 4 repos + cached invocation |
