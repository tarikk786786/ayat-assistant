# Security Report

## Secret & Credential Hygiene
- **Working Tree (`HEAD`)**: Tracked secrets = `0`. Sensitive files (`config/api_keys.json`, `.env`, `config/certs/`, `config/asterisk/`, `memory/long_term.json`, `memory/call_history.json`) are excluded in `.gitignore`.
- **Gitleaks Scan (`gitleaks detect --source . --redact`)**:
  - `HEAD` contains no live credential files.
  - Historical Git commits `fdfb2f97` (`config/api_keys.json`), `067f5289` (`config/certs/jarvis.key`), and `7fe0d969` (`tools/test_realistic_workflows.py` test fixture) remain in Git history; history rewrite requires explicit owner approval and key rotation if previously pushed publicly.
- **Production EXE (`dist/AYAT/`)**: Verified `0` secret files bundled (`api_keys.json`, `.env`, `jarvis.key`, `long_term.json`, `pjsip.conf`).
- **Dependency Vulnerability Scan (`trivy`)**: `trivy fs requirements.txt` timed out fetching `mirror.gcr.io/aquasec/trivy-db:2` (`context deadline exceeded`); offline/unblocked Trivy DB run remains pending.
- **Runtime Controls**: Emergency stop (`core/security_hub.py`), HTTPS TLS (`8001`), short-lived HMAC call tokens (`core/call_manager.py`), and rate limiting (`120` frames/s, `32 KB` max frame) verified by `test_calling_system.py` and `test_p0_fixes.py`.
