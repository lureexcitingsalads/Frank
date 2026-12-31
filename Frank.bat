@echo off
if defined FRANK_TRACE echo on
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
rem ROOT is the drive's Frank folder (e.g. S:\OLLM). The program lives in ROOT\Program\Frank.
for %%I in ("%FRANK_APP%..") do set "UP=%%~fI"
for %%I in ("%UP%") do set "UPNAME=%%~nxI"
set "ROOT=%UP%"
if /i "%UPNAME%"=="Program" for %%I in ("%UP%\..") do set "ROOT=%%~fI"
if /i "%UPNAME%"=="Program" goto tidy_done
rem One-time tidy-up on a portable drive: move the program and its Python/Ollama into Program\.
rem Nothing runs from them yet, so the folders can be renamed. They move together or not at all
rem (the drive's Python finds Frank by the relative path ..\..\Frank). If Windows refuses, e.g. a
rem window is open in there, everything stays where it is and Frank starts as before.
rem Only from the temporary copy: a launcher running from inside Frank\ can't move its own folder
rem (Windows reads the next line from the file, which would no longer be there).
if /i "%~dp0"=="%FRANK_APP%" goto tidy_done
for %%I in ("%FRANK_APP:~0,-1%") do set "APPNAME=%%~nxI"
if /i not "%APPNAME%"=="Frank" goto tidy_done
if not exist "%ROOT%\runtime\python\python.exe" goto tidy_done
if exist "%ROOT%\Program\Frank\" goto tidy_done
if exist "%ROOT%\Program\runtime\" goto tidy_done
cd /d "%ROOT%"
if not exist "%ROOT%\Program\" mkdir "%ROOT%\Program"
move "%ROOT%\runtime" "%ROOT%\Program\runtime" >nul 2>&1 || goto tidy_done
move "%ROOT%\Frank" "%ROOT%\Program\Frank" >nul 2>&1 || goto tidy_undo
set "FRANK_APP=%ROOT%\Program\Frank\"
echo   Tidied the drive: the program and its Python/Ollama are now in %ROOT%\Program
goto tidy_done
:tidy_undo
move "%ROOT%\Program\runtime" "%ROOT%\runtime" >nul 2>&1
:tidy_done
set "RT=%ROOT%\runtime"
if exist "%ROOT%\Program\runtime\" set "RT=%ROOT%\Program\runtime"
rem (tests: stop after the tidy-up, before starting anything)
if defined FRANK_TIDY_ONLY echo tidy-only: app=%FRANK_APP% runtime=%RT%& exit /b 0
cd /d "%FRANK_APP%"
set "KB_DATA_ROOT=%ROOT%"
set "ASKED="

:detect
set "PY="
set "OLL="
if exist "%RT%\python\python.exe" set "PY=%RT%\python\python.exe"
if not defined PY ( py -c "import sqlite3" >nul 2>nul && set "PY=py" )
if not defined PY ( python -c "import sqlite3" >nul 2>nul && set "PY=python" )
if exist "%RT%\ollama\ollama.exe" set "OLL=drive"
if not defined OLL ( where ollama >nul 2>nul && set "OLL=pc" )
if not defined OLL ( curl.exe -s -o nul http://127.0.0.1:11434/ >nul 2>nul && set "OLL=pc" )

if defined PY if defined OLL goto run
if defined ASKED goto missing
set "ASKED=1"
echo.
echo   Frank needs a one-time setup on this drive.
echo   It downloads Python and Ollama (about 2 GB) into:
echo       %RT%
echo   After that, this folder runs on any Windows PC with nothing to install.
echo.
choice /c YN /m "  Download now (needs internet)"
if errorlevel 2 goto missing
powershell -NoProfile -ExecutionPolicy Bypass -File "%FRANK_APP%Make-Portable.ps1"
set "RT=%ROOT%\runtime"
if exist "%ROOT%\Program\runtime\" set "RT=%ROOT%\Program\runtime"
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
  rem Models stay in memory until Frank closes: loading one again takes about a minute
  set "OLLAMA_KEEP_ALIVE=-1"
  set "KB_LLM_URL=http://127.0.0.1:11435/v1"
  echo   Starting the model server from this drive...
  start "" /b "%RT%\ollama\ollama.exe" serve > "%RT%\ollama.log" 2>&1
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
