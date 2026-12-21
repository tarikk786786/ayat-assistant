# AYAT Engineering Rules

1. **Backend Before Visuals**: Fix settings, communication, and real runtime behavior before UI polish.
2. **One Authoritative Settings Service**: All personality, voice, language, and resource settings flow through `core/settings_service.py` with atomic writes and validation.
3. **Every Control Has a Real Handler**: Never ship placeholder buttons, fake connected states, or raw JSON as the primary user-facing UI.
4. **Thread Safety**: Read Qt widget values on the GUI thread; execute background work via bounded pools (`max_workers=4`) and emit Qt signals.
5. **Continuous Verification**: Run `tools/ayat_doctor.py --mode full` (3 consecutive passes for release changes), rebuild `AYAT.exe`, restart live app, and verify actual state.
