@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating local virtual environment (.venv) ...
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 (
    echo Failed to create .venv. Install Python 3.12 from https://www.python.org/downloads/windows/ with "Add Python to PATH" and Tcl/Tk, then run again.
    pause
    exit /b 1
  )
)
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo Dependency install failed. Check your network, then run again.
  pause
  exit /b 1
)
start "" ".venv\Scripts\python.exe" app.py
endlocal
