# AYAT Two-Way AI Calling System — Architecture & Deliverables

## 1. Technology Selection & Justification
- **Primary Real-Time Transport (`AudioWorklet + Authenticated TLS WebSocket`)**:
  - Selected for zero extra media servers, `< 20 ms` framing overhead, and native compatibility with iPhone Safari & Android Chrome over HTTPS (`dashboard/server.py` port `8001`).
  - Fixed the 375 pkt/s AudioWorklet overflow by adding continuous fractional resampling + exact **20 ms (320-sample @ 16 kHz = 640-byte)** batching (`50 pkts/s`, well under `MAX_FRAMES_PER_SEC = 120`).
- **Remote NAT Traversal (`aiortc` + self-hosted `coturn` vs `LiveKit`)**:
  - `aiortc` (BSD-3-Clause) + `coturn` (BSD-3-Clause) is the lightest single-user WebRTC stack for FastAPI/Python on Windows without running a separate Go/Rust media server + Redis.
  - `LiveKit` + `LiveKit SIP` (Apache-2.0) is supported as an optional adapter when scaling to multi-party rooms or cloud SIP trunks.
- **Native Mobile (`Flutter` vs Mobile Web)**:
  - Mobile Web (`dashboard/static/app.html`) works immediately on iPhone Safari & Android Chrome while the browser tab is open.
  - True background/lock-screen/CallKit/Android Telecom calling requires a native wrapper (**Flutter** with `flutter_webrtc` + `flutter_callkit_incoming` / Android `ConnectionService` + iOS `CallKit` + `PushKit`).

## 2. Feature Status Classification
| Feature | Status | Notes |
|---|---|---|
| 20 ms AudioWorklet + Continuous Fractional Resampler (44.1/48 kHz -> 16 kHz) | **WORKING AND TESTED** | Verified `3,000` pkts / 60s at 48 kHz & 44.1 kHz |
| `CallManager` 11-state lifecycle, HMAC tokens, replay/rate limits, history | **WORKING AND TESTED** | `tools/test_calling_system.py` |
| Bidirectional `/ws/call-audio` + `/api/call/*` + `/api/call/ice-config` | **WORKING AND TESTED** | Verified via ASGI `TestClient` |
| Desktop mic pause & restore during phone calls | **WORKING AND TESTED** | `_phone_active` in `main.py` |
| Real-time barge-in & playback cancellation | **IMPLEMENTED BUT UNVERIFIED** | Verified in code; needs live over-the-air phone test |
| WebRTC `aiortc` + `coturn` NAT traversal | **CONFIGURATION ONLY** | `/api/call/ice-config` ready; requires `pip install aiortc` + `coturn` |
| SIP / LiveKit SIP / Asterisk / FreeSWITCH / WhatsApp Business Calling | **REQUIRES EXTERNAL SERVICE** | Disabled by default in `core/telecom_adapters.py` |
| Native iOS CallKit / Android Telecom background calling | **NOT IMPLEMENTED** | Requires native Flutter/Swift/Kotlin app |

## 3. Self-Hosting & Remote Connectivity
- **LAN / Wi-Fi**: Start **CONTROLS → Remote Control** in AYAT, scan QR / enter 6-digit PIN, trust the local self-signed cert on `https://<LAN-IP>:8001`.
- **Remote Internet (Free / Private)**: Use **Tailscale** or **Cloudflare Tunnel** pointing to `https://127.0.0.1:8001`, or configure `coturn_url`, `coturn_username`, `coturn_credential` in `config/api_keys.json` for TURN relay.

## 4. iPhone Safari & Android Chrome Testing Checklist
1. Connect phone to same Wi-Fi (or Tailscale).
2. Open `https://<PC-LAN-IP>:8001` and accept the local TLS certificate.
3. Log in with the 6-digit PIN from AYAT **Remote Control**.
4. Tap **📞 Call AYAT** → grant Microphone permission → verify `ACTIVE` state & timer.
5. Test **Mute**, **Hold**, **Speaker**, **End**, and **🛑 Stop** (Emergency Stop).

## 5. Cost & Infrastructure
- **Primary In-App Calling**: **$0** (uses your existing Gemini key + local TLS WebSocket).
- **Self-Hosted `coturn` / Asterisk / FreeSWITCH**: **$0** software license (VPS bandwidth only if hosted remotely).
- **WhatsApp Business Calling / SIP Trunks / LiveKit Cloud**: Optional paid third-party services, disabled by default.

## 6. Backup & Rollback
- **Backup**: `AYAT HUB (Ctrl+H) → 18. Backup & Recovery → CREATE BACKUP`.
- **Rollback**: `git reset --hard <commit>` or `core.backup_manager.restore_backup(zip_path)`.
