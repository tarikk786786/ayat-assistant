# Research and Tool Selection

| Need | Selected Open-Source Tool | License | Cost | Rationale |
|---|---|---|---|---|
| Desktop UI | PyQt6 (existing) + QPainter software renderer | GPL/Commercial | Free | Native Windows rendering (~150-270 MB RSS live), avoids bundling Chromium/Electron or rewriting 18 panels. |
| Mobile/Browser Calling | Native `AudioWorklet` + `wss://` (`8001`) | Built-in Web APIs | Free | 20ms PCM16 framing, zero extra media servers, works over LAN & Tailscale (`100.95.111.54`). |
| Self-Hosted SIP Calling | Asterisk (`app_audiosocket` + ARI) + Linphone | GPLv2 / GPLv3 | Free | Native SIP/RTP with Android & iOS clients; AudioSocket bridges cleanly to AYAT on TCP `9092`. |
| Push Fallback | `ntfy` (`ntfy.sh` or self-hosted) | Apache-2.0 / GPLv2 | Free | Zero-SIM urgent push alerts when SIP/browser call cannot connect. |
| Lint / Secret Scan / Packaging | `ruff`, `gitleaks`, `PyInstaller` (dev-only) | MIT / Apache / GPL | Free | Fast static checks and secret-free Windows `--onedir` packaging (`dist/AYAT/AYAT.exe`). |
