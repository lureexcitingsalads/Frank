@echo off
rem Starts OffLM entirely from this drive: portable Ollama + portable Python.
rem Set up once with Make-Portable.ps1. Close this window to stop everything.
setlocal
cd /d "%~dp0"
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=%ROOT%\runtime\python\python.exe"
set "OLLAMA=%ROOT%\runtime\ollama\ollama.exe"
set "OLLAMA_MODELS=%ROOT%\models"
set "OLLAMA_CONTEXT_LENGTH=8192"
set "KB_PACKS=%~dp0packs"

if not exist "%PY%" (
  echo Portable Python not found in %ROOT%\runtime\python
  echo Run Make-Portable.ps1 first ^(right-click it, "Run with PowerShell"^).
  pause & exit /b 1
)

rem Is an Ollama server already running on this PC?
curl.exe -s -o nul http://127.0.0.1:11434/ >nul 2>nul
if %errorlevel%==0 (
  echo Note: an Ollama is already running on this PC - using it.
  echo       Its models may differ from the ones on this drive.
) else if exist "%OLLAMA%" (
  echo Starting portable Ollama ^(models: %OLLAMA_MODELS%^)...
  start "" /b "%OLLAMA%" serve > "%ROOT%\runtime\ollama.log" 2>&1
  timeout /t 3 /nobreak >nul
) else (
  echo Portable Ollama not found - Search works, Ask needs a model server.
)

"%PY%" -m kb serve %*
if errorlevel 1 pause
