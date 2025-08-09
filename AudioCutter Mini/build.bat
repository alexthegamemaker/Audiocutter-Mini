@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Virtual environment not found. Run setup.bat first.
  pause
  exit /b 1
)

set ONEFILE=
if /I "%1"=="--onefile" set ONEFILE=--onefile

".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install pyinstaller >nul 2>&1

powershell -ExecutionPolicy Bypass -File .\build.ps1 %ONEFILE%

echo.
echo Build finished. See dist\
pause


