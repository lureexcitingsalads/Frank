@echo off
rem Double-click to start OffLM in your browser. Close this window to stop it.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -m kb serve %*) else (python -m kb serve %*)
if errorlevel 1 pause
