@echo off
title OmniPilot AI
cd /d "%~dp0"

:: Terminate any stale OmniPilot processes
powershell -NoProfile -Command "$curr = [System.Diagnostics.Process]::GetCurrentProcess().Id; Get-CimInstance Win32_Process | Where-Object { ($_.CommandLine -like '*desktop_app.py*' -or $_.CommandLine -like '*main.py*') -and $_.ProcessId -ne $curr } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"

:: Launch sleek compact bar directly with pythonw (prefer local venv if present)
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
) else (
    start "" pythonw "%~dp0main.py"
)
