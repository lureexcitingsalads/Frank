@echo off
rem Start OffLM so your phone/tablet can use it (same Wi-Fi, or via Tailscale).
rem Needs a password set once:  [Environment]::SetEnvironmentVariable("KB_PASSWORD","your-password","User")
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -m kb serve --host 0.0.0.0 %*) else (python -m kb serve --host 0.0.0.0 %*)
pause
