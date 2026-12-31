@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" plugin\install.py
) else (
  py -3 plugin\install.py
)
if errorlevel 1 pause
