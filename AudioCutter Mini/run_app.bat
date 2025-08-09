@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment not found. Run setup.bat first.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt >nul 2>&1

".venv\Scripts\python.exe" -m app.main
if errorlevel 1 (
  echo.
  echo The app exited with an error. Showing last 50 lines of log (if any):
  echo (No log file configured yet.)
  echo.
  pause
)


