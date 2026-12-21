# AYAT Development Rules

1. Preserve `AGENTS.md` Qt-thread and plugin rules.
2. Maintain one authoritative AI controller (`core/multi_brain.py` + `core/gemini.py`).
3. Never add Ollama, heavy local models, or mandatory paid APIs.
4. Keep `truststore` TLS verification enabled; never disable certificate verification.
5. Enforce `is_emergency_stopped()` and `wrap_untrusted()` on all external/tool paths.
6. Never commit `config/api_keys.json`, `.env`, or personal data.
7. Update `docs/AYAT_CURRENT_STATUS.md` and `docs/AYAT_DECISION_LOG.md` when architecture or verified behavior changes.
