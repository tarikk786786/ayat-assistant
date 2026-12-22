# Build and Install Guide

## Building the Windows Production Executable
1. Ensure dev dependencies (`pyinstaller`, `pywin32`) are installed in `evaluation/.venv`.
2. Run:
   ```powershell
   .\evaluation\.venv\Scripts\python.exe build_windows_exe.py
   ```
3. Output is created in `dist\AYAT\AYAT.exe` (`23.66 MB` EXE, `434.03 MB` total folder) with `config/ayat.ico` and **zero** bundled secrets or user memories.

## Running & Upgrading
- **Production EXE**: Launch `dist\AYAT\AYAT.exe`. On first run it creates user data in its local `config/` and `memory/` folders.
- **Workspace Launcher (with your existing `config/api_keys.json` and `memory/long_term.json`)**: `C:\Users\tarik\Desktop\AYAT.lnk`.
- **Asterisk PBX (WSL2 Ubuntu)**:
  ```powershell
  wsl -d Ubuntu -- bash /mnt/c/Users/tarik/.gemini/antigravity/scratch/ayat-assistant/config/asterisk/install_asterisk_wsl.sh
  ```

## Codex candidate acceptance — clean Windows checkout

Use a fresh separate checkout of the repair branch, not the directory containing
your current personal settings. Activate the existing approved build environment
(or create a fresh venv and install the repository requirements and PyInstaller).
Optional Edge TTS, miniaudio and MCP are included if installed; no large models
are downloaded by the build.

```powershell
python tools/candidate_acceptance.py --build --smoke
```

This first-run smoke launches only the new candidate and closes that process.
It rejects known bundled private runtime files, verifies six exact bundled
brain sources, records launcher and full folder bytes, then checks that a
real AYAT setup window opens and remains alive briefly. The JSON report is
`qa-candidate.json`. It does not replace an existing installation, modify
shortcuts, configure accounts, or certify microphone response or live providers.

After it passes, extract/use the full portable folder (not only the EXE).
Manually finish first-run setup using your own approved free provider, test
Hindi/Urdu/Hinglish speech and interruption, check voice selection and camera
permission, then test 55-inch fullscreen/TV mode and any desired integrations.
Do not migrate existing settings until the new candidate passes.
