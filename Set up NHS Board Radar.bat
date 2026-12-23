@echo off
rem Installs everything NHS Board Radar needs, inside this folder and your own user account. The Start file
rem runs this by itself the first time. Double-click it to repair an installation; it is safe to run again.
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set "PATH=%~dp0tools;%USERPROFILE%\.local\bin;%PATH%"

echo Setting up NHS Board Radar in: %CD%
echo This happens once and takes a few minutes. Lots of text will scroll past; that is normal.
echo.

echo Step 1 of 4: the tool that manages Python (uv)
where uv >nul 2>nul
if errorlevel 1 (
  echo   Not installed yet. Downloading it from astral.sh, the publisher ...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  if errorlevel 1 goto failed
)
where uv >nul 2>nul
if errorlevel 1 (
  echo   uv was installed but cannot be found yet. Close this window and double-click this file again.
  goto failed
)

echo Step 2 of 4: Python and the libraries (a few minutes the first time)
uv sync
if errorlevel 1 goto failed

echo Step 3 of 4: the built-in browser used for the few NHS sites that need one
uv run playwright install chromium
if errorlevel 1 echo   Could not install it. The tool still works; a few sites will be skipped until this succeeds.

echo Step 4 of 4: checking the organisation list and the database
uv run papers registry sync
if errorlevel 1 goto failed

>".venv\ready.txt" echo %CD%
echo.
echo ALL DONE.
echo.
if defined NBR_FROM_START exit /b 0
echo To use NHS Board Radar, double-click "Start NHS Board Radar.bat".
echo.
pause
exit /b 0

:failed
echo.
echo SET-UP DID NOT FINISH. Nothing is broken. Check the internet connection and double-click this file again.
echo.
pause
exit /b 1
