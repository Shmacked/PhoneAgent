@echo off
setlocal
set "ROOT="
if exist "%~dp0root.txt" (
  set /p ROOT=<"%~dp0root.txt"
)
if "%ROOT%"=="" (
  echo PhoneAgent plugin is missing root.txt. Run Install Cursor plugin.bat. 1>&2
  exit /b 1
)
set "PYTHONPATH=%ROOT%"
"%ROOT%\.venv\Scripts\python.exe" -m phone_remote.mcp_server
