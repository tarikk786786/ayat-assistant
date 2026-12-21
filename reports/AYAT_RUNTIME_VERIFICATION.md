# AYAT Runtime Verification

- **Production Python Runtime**: `C:\Users\tarik\AppData\Roaming\uv\python\cpython-3.12-windows-x86_64-none\pythonw.exe` (`main.py`).
- **Desktop Shortcut**: `C:\Users\tarik\Desktop\AYAT.lnk`.
- **Packaged Executable**: `dist/AYAT/AYAT.exe` (rebuilt after Control Center & settings fixes).
- **Verified Behaviors**:
  - `truststore.inject_into_ssl()` resolves Windows Root CA chain (zero `SSLCertVerificationError` on live `main.py` launch).
  - Authoritative local awareness startup pipeline returns live Balasore/Odisha headlines & weather (5/5 cold-start runs).
  - Bounded `ThreadPoolExecutor(max_workers=4)` prevents unbounded thread spawning in Control Center.
  - All 18/18 `AyatControlCenter` sections render and navigate cleanly.
- **Blocked Interactive Items**: Live mic/speaker Hindi/Urdu prosody, Kokoro-82M (`kokoro`/`edge_tts` missing in `uv` Python), valid `GROQ_API_KEY`, Activepieces/RSSHub/LiveKit server URLs, and multi-DPI physical visual checks.
