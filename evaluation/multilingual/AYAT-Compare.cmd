@echo off
setlocal
cd /d "%~dp0"
echo This test sends 12 bundled public clips to Groq and Sarvam each.
echo Provider charges or quotas may apply. No personal audio is used.
choice /C YN /M "Run the live comparison"
if errorlevel 2 exit /b
where py >nul 2>nul
if errorlevel 1 (
    python -I compare.py --live --prompt
) else (
    py -3 -I compare.py --live --prompt
)
pause
