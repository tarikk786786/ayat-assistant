# AYAT Assistant — Run State Checkpoint

- **Branch**: `ayat-upgrade` (synced with `main`)
- **Verified Tests**: `test_p0_fixes.py` (PASS), `test_realistic_workflows.py` (PASS), `test_multi_brain.py` (PASS), `test_api_hub.py` (PASS), `test_ayat_upgrade.py` (PASS), `test_calling_system.py` (PASS), `evaluation/evaluate.py --all` (683 PASS / 0 FAIL / 317 NOT_TESTED).
- **Open Failures**: `tools/test_window_control.py` (3 failures on Windows 11 minimize & virtual monitor 2).
- **Next Actionable Items (User / External)**:
  1. Rotate API keys previously exposed in chat or earlier Git history; confirm if Git history rewrite (`git filter-repo`) is desired.
  2. Approve optional `.venv` installation for `kokoro>=0.9`, `edge-tts`, `openwakeword`, `faster-whisper`.
  3. Update `GROQ_API_KEY` / `SARVAM_API_KEY` in `.env` and start `Ollama` if local LLM fallback is desired.
