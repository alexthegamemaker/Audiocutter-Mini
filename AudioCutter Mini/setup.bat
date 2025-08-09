@echo off
setlocal ENABLEDELAYEDEXPANSION
cd /d "%~dp0"

echo [1/5] Checking for Python...
set "PYCMD=%~1"
if not defined PYCMD (
  set "PYCMD=python"
  where %PYCMD% >nul 2>&1
  if errorlevel 1 (
    set "PYCMD=python3"
    where %PYCMD% >nul 2>&1
  )
  if errorlevel 1 (
    for /f "tokens=*" %%P in ('where py 2^>nul') do set "PYCMD=py"
  )
)
if exist "%PYCMD%" goto :havepython
where %PYCMD% >nul 2>&1 && goto :havepython

rem Attempt auto-discovery in common install locations
set "PYFOUND="
if defined LOCALAPPDATA (
  if exist "%LOCALAPPDATA%\Programs\Python" (
    for /f "delims=" %%F in ('dir /b /s "%LOCALAPPDATA%\Programs\Python\python.exe" 2^>nul') do (
      if not defined PYFOUND set "PYFOUND=%%F"
    )
  )
)
if not defined PYFOUND (
  if defined ProgramFiles (
    for /f "delims=" %%F in ('dir /b /s "%ProgramFiles%\Python*\python.exe" 2^>nul') do (
      if not defined PYFOUND set "PYFOUND=%%F"
    )
  )
)
if not defined PYFOUND (
  if not "%ProgramFiles(x86)%"=="" (
    for /f "delims=" %%F in ('dir /b /s "%ProgramFiles(x86)%\Python*\python.exe" 2^>nul') do (
      if not defined PYFOUND set "PYFOUND=%%F"
    )
  )
)
if defined PYFOUND (
  set "PYCMD=%PYFOUND%"
  goto :havepython
)

echo Python not found.
echo - If installed from python.org, pass its full path to this script, e.g.:
echo   setup.bat "C:\Users\%USERNAME%\AppData\Local\Programs\Python\Python311\python.exe"
echo - Or install Python 3.10+ (check "Add to PATH"): https://www.python.org/downloads/
echo - Also ensure Windows "App execution aliases" for python/python3 are turned off if they interfere.
start "" "ms-settings:appsfeatures-appalias"
start "" "https://www.python.org/downloads/"
goto :end

:havepython

echo [2/5] Creating virtual environment .venv ...
%PYCMD% -m venv ".venv"
if errorlevel 1 (
  echo Failed to create virtual environment.
  goto :end
)

set "PYTHON=.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  set "PYTHON=.venv\Scripts\pythonw.exe"
)

echo [3/5] Upgrading pip...
"%PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto :end

echo [4/5] Installing dependencies...
"%PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :end
"%PYTHON%" -m pip install pyinstaller
if errorlevel 1 goto :end

echo [5/5] Checking for ffmpeg...
where ffmpeg >nul 2>&1
if errorlevel 1 (
  where winget >nul 2>&1
  if not errorlevel 1 (
    echo ffmpeg not found. Attempting to install via winget...
    winget install --id FFmpeg.FFmpeg -e --accept-package-agreements --accept-source-agreements --silent
    if errorlevel 1 (
      echo winget install of ffmpeg failed or was canceled. You can instead place ffmpeg.exe and ffprobe.exe under vendor\ffmpeg\bin.
    )
  ) else (
    echo ffmpeg not found and winget not available. Install ffmpeg manually or place ffmpeg.exe and ffprobe.exe under vendor\ffmpeg\bin.
    echo Download: https://www.gyan.dev/ffmpeg/builds/
  )
  echo.
) else (
  echo ffmpeg is available on PATH.
)

echo.
echo Setup complete.
echo You can run the app now with run_app.bat
echo.
pause

:end
endlocal


