# Research Log

- **UI Framework**: Kept native PyQt6 + QPainter software renderer (`248.7 MB` live RSS, `97.8 MB` frozen setup RAM) rather than bundling Electron/Chromium or rewriting 18 panels in Tauri/Slint.
- **Mobile Calling**: Native `AudioWorklet` + `wss://` (`8001`) over Wi-Fi and Tailscale (`100.95.111.54`) + self-hosted Asterisk (`22.5.2`) in WSL2 Ubuntu with `AudioSocket` (`9092`) + `ntfy` push fallback.
- **Packaging**: PyInstaller `--onedir --windowed` (`23.66 MB` EXE, `0` secret files) with dev tools isolated in `evaluation/.venv`.
