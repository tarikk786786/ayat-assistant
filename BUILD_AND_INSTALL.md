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
