# Dependency and Cost Audit

- **Runtime Dependencies**: Defined in `requirements.txt` (PyQt6, sounddevice, numpy, google-genai, httpx, requests, beautifulsoup4, playwright, yt-dlp, pyautogui, pyperclip, pillow, opencv-python, mss, psutil, send2trash, python-pptx, fastapi, uvicorn, cryptography, python-multipart, qrcode, Windows COM/audio packages).
- **Dev/Build-Only Dependencies (Isolated in `evaluation/.venv`, excluded from `dist/AYAT/`)**: `pytest`, `deepeval`, `ruff`, `coverage`, `pyinstaller`, `pywin32`.
- **Mandatory Paid Subscriptions**: None (`$0`). Free-first design:
  - In-App Calling: Free (`AudioWorklet` + `wss://` over Wi-Fi or Tailscale).
  - Self-Hosted SIP: Free (Asterisk PBX + Linphone + `ntfy` fallback).
  - Regular Carrier SIM Calls: Optional Windows Phone Link `tel:` only when user clicks it.
