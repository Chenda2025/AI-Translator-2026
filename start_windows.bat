@echo off
REM AI Video Pro - One-Click Windows Local Launcher
cd /d "%~dp0"

echo ==========================================
echo   AI Video Pro - Starting Local Studio...
echo ==========================================

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python 3.11/3.12 is not installed.
    echo Download it from https://www.python.org/downloads/ and check "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating local Python virtual environment (.venv)...
    python -m venv .venv
)

echo [2/3] Checking and installing required packages...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\pip.exe" install -r requirements.txt

echo [3/3] Launching AI Video Pro at http://127.0.0.1:5001 ...
start "" cmd /c "timeout /t 3 >nul && start http://127.0.0.1:5001"
".venv\Scripts\flask.exe" --app main run --host 0.0.0.0 --port 5001
pause
