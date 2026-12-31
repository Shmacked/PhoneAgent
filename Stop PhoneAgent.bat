@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m phone_remote stop
) else (
  py -3 -m phone_remote stop
)
if errorlevel 1 pause
