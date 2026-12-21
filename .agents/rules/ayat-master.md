---
trigger: always_on
description: Permanent AYAT Master Development Instructions, hardware profile, and engineering rules.
---

# AYAT Permanent Workspace Rules

Before any substantial modification in `ayat-assistant`:
1. Read `AGENTS.md`, `docs/AYAT_MASTER_REQUIREMENTS.md`, `docs/AYAT_HARDWARE_PROFILE.md`, and `docs/AYAT_CURRENT_STATUS.md`.
2. Respect target hardware constraints: Intel Core i5 3rd gen, 8 GB RAM, 1 GB GPU, Windows PC, limited storage.
3. Never introduce Ollama, heavy local models, duplicate AI brains, or mandatory paid infrastructure.
4. Keep voice priority: Hindi & Urdu first -> Hinglish -> English, with AYAT's caring Indian Muslim female persona.
5. Never expose secrets, fake connected/working statuses, or bypass `is_emergency_stopped()`.
6. Verify changes with `tools/ayat_doctor.py` and keep `docs/AYAT_CURRENT_STATUS.md` accurate.
