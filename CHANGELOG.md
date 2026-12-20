# AYAT Assistant — Changelog

## 2026-12-20 (`ayat-upgrade`)
- **Providers & Brain**: Added `providers/llm_multibrain.py` (9-provider router) and `providers/tts_kokoro.py` (Kokoro-82M `hf_alpha`/`hf_beta` + EdgeTTS fallback) to `providers/registry.py`; wired `MultiBrain` fallback into `main.py._on_text_command()`.
- **Memory**: Added API-key storage guard, `deduplicate_memory()`, and `export_memory()` to `memory/memory_manager.py`.
- **UI & Clocks**: Converted remaining 24h clocks in `gui/window.py` and `gui/widgets.py` to 12h AM/PM; replaced remaining user-facing `JARVIS` strings in `gui/overlays.py`, `gui/widgets.py`, and `gui/window.py` with `AYAT`.
- **P0 Repairs**: Untracked sensitive/runtime files from Git (`588f30c`), enforced `mic_enabled` in `WakeWordDetector.feed()` & `main.py`, fixed `AyatControlCenter` Nearby News thread-safe `pyqtSignal` + source filters, normalized `\r\n` -> `\n` in `verify_brain_integrity()`, and removed tautological DeepEval echo in `evaluation/evaluate.py`.
- **Docs & Tests**: Added `tools/test_p0_fixes.py`, `tools/test_realistic_workflows.py`, and engineering ledgers (`MASTER_REQUIREMENTS.md`, `ARCHITECTURE.md`, `IMPLEMENTATION_STATUS.md`, `BUG_REPORT.md`, `TEST_REPORT.md`, `CHANGELOG.md`, `RUN_STATE.md`).
