# Known Limitations & Blocked Items

1. **Asterisk Server Not Yet Installed in WSL2 Ubuntu**:
   - `core/asterisk_bridge.py` and `config/asterisk/*` (including `install_asterisk_wsl.sh`) are generated and verified via TCP loopback tests, but `asterisk` is not yet installed inside WSL2 Ubuntu (`sudo apt-get install -y asterisk`). Real phone-to-AYAT SIP calls via Linphone remain pending until WSL2 setup + phone registration are completed.
2. **Physical Microphone & Real Phone Hardware**:
   - Local microphone on this session logged `Mic temporarily unavailable` during headless checks; real-ear audio/prosody and physical Android/iOS Linphone ringing require live hardware testing.
3. **Trivy Vulnerability DB Download**:
   - `trivy fs requirements.txt` timed out reaching `mirror.gcr.io/aquasec/trivy-db:2`; run again when mirror access is available.
4. **Historical Git Commits**:
   - Earlier commits (`fdfb2f97`, `067f5289`) remain in Git history; `HEAD` is clean (`0` tracked secret files).
