@echo off
setlocal
cd /d "%~dp0..\gateway"
if not exist ".venv\Scripts\python.exe" (
    echo Missing virtual environment. See README.md for setup instructions.
    exit /b 1
)
".venv\Scripts\python.exe" -m app.reset_pin
exit /b %errorlevel%
