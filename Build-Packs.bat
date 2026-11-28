@echo off
rem Double-click to turn every download into a knowledge pack:
rem   ..\zims\*.zim            (Kiwix: Stack Exchange, iFixit, ...)
rem   ..\dumps\*.xml.bz2       (Wikipedia / Wikibooks dumps)
rem Packs that are already built are skipped. Refresh the OffLM page afterwards.
setlocal
cd /d "%~dp0"
for %%I in ("%~dp0..") do set "ROOT=%%~fI"

set "PY="
if exist "%ROOT%\runtime\python\python.exe" set "PY=%ROOT%\runtime\python\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py"
if not defined PY set "PY=python"

if not exist "%ROOT%\zims" mkdir "%ROOT%\zims"
if not exist "%ROOT%\dumps" mkdir "%ROOT%\dumps"

set FOUND=0
for %%F in ("%ROOT%\zims\*.zim") do (
  set FOUND=1
  echo.
  echo === %%~nxF
  %PY% -m kb ingest-zim "%%F"
)
for %%F in ("%ROOT%\dumps\*.xml.bz2") do (
  set FOUND=1
  echo.
  echo === %%~nxF
  %PY% -m kb ingest-wiki "%%F"
)
if %FOUND%==0 (
  echo No downloads found. Put .zim files in %ROOT%\zims
  echo and Wikipedia .xml.bz2 dumps in %ROOT%\dumps, then run this again.
)
echo.
echo Finished. "exists" messages above just mean that pack was already built.
%PY% -m kb list
pause
