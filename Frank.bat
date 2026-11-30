@echo off
title Frank
rem ======================================================================
rem  Start Frank. Double-click this (or "Start Frank" one folder up).
rem  Works from a USB drive on any Windows PC: it uses the Python and Ollama
rem  stored on the drive (runtime\), and offers a one-time setup if missing.
rem  Keep this window open while you use Frank. Close it to stop.
rem ======================================================================
rem Run from a temporary copy: Windows reads .bat files while running them,
rem and an update may replace this file. The copy is never touched.
if not defined FRANK_APP (
  set "FRANK_APP=%~dp0"
  copy /y "%~f0" "%TEMP%\frank-launcher.bat" >nul
  "%TEMP%\frank-launcher.bat" %*
)
setlocal
cd /d "%FRANK_APP%"
for %%I in ("%FRANK_APP%..") do set "ROOT=%%~fI"
set "KB_DATA_ROOT=%ROOT%"
set "ASKED="

:detect
set "PY="
set "OLL="
if exist "%ROOT%\runtime\python\python.exe" set "PY=%ROOT%\runtime\python\python.exe"
if not defined PY ( py -c "import sqlite3" >nul 2>nul && set "PY=py" )
if not defined PY ( python -c "import sqlite3" >nul 2>nul && set "PY=python" )
if exist "%ROOT%\runtime\ollama\ollama.exe" set "OLL=drive"
if not defined OLL ( where ollama >nul 2>nul && set "OLL=pc" )
if not defined OLL ( curl.exe -s -o nul http://127.0.0.1:11434/ >nul 2>nul && set "OLL=pc" )

if defined PY if defined OLL goto run
if defined ASKED goto missing
set "ASKED=1"
echo.
echo   Frank needs a one-time setup on this drive.
echo   It downloads Python and Ollama (about 2 GB) into:
echo       %ROOT%\runtime
echo   After that, this folder runs on any Windows PC with nothing to install.
echo.
choice /c YN /m "  Download now (needs internet)"
if errorlevel 2 goto missing
powershell -NoProfile -ExecutionPolicy Bypass -File "%FRANK_APP%Make-Portable.ps1"
goto detect

:missing
if not defined PY (
  echo.
  echo   Frank can't start without Python. Run this again and choose Y to set it up.
  pause
  exit /b 1
)
echo   No model server found: Search works, Ask needs Ollama.

:run
if "%OLL%"=="drive" (
  rem The drive's own Ollama, on its own port so it never clashes with one installed on this PC
  set "OLLAMA_HOST=127.0.0.1:11435"
  set "OLLAMA_MODELS=%ROOT%\models"
  set "OLLAMA_CONTEXT_LENGTH=8192"
  set "KB_LLM_URL=http://127.0.0.1:11435/v1"
  echo   Starting the model server from this drive...
  start "" /b "%ROOT%\runtime\ollama\ollama.exe" serve > "%ROOT%\runtime\ollama.log" 2>&1
  timeout /t 2 /nobreak >nul
)
if "%OLL%"=="pc" (
  curl.exe -s -o nul http://127.0.0.1:11434/ >nul 2>nul || (
    if exist "%ROOT%\models\manifests" set "OLLAMA_MODELS=%ROOT%\models"
    start "" /b ollama serve >nul 2>&1
    timeout /t 2 /nobreak >nul
  )
)
echo.
:serve
"%PY%" -m kb serve %*
rem Exit code 3 = Frank updated itself: start the new version.
if %errorlevel%==3 (
  echo.
  echo   Restarting Frank with the new version...
  echo.
  goto serve
)
if errorlevel 1 pause
