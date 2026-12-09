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
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt "pyinstaller>=6,<7"
if errorlevel 1 (
  echo PyInstaller install failed. Check your network, then run again.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onedir --windowed --name ResearchPDFConverter --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-data jsonschema --collect-data jsonschema_specifications packaging_entry.py
if errorlevel 1 (
  echo PyInstaller build failed.
  pause
  exit /b 1
)
echo.
echo Build finished: dist\ResearchPDFConverter\ResearchPDFConverter.exe
pause
endlocal
