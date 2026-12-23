@echo off
setlocal
cd /d "%~dp0"
for %%P in ("..\.venv\Scripts\python.exe" "%USERPROFILE%\.local\bin\python.exe") do (
  if exist "%%~P" (
    "%%~P" -I voice_windows.py
    goto end
  )
)
where py >nul 2>nul
if not errorlevel 1 (
  py -3 -I voice_windows.py
) else (
  python -I voice_windows.py
)
:end
pause
