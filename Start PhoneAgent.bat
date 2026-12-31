@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  start "" ".venv\Scripts\pythonw.exe" -m phone_remote tray
) else (
  start "" pyw -3 -m phone_remote tray
)
