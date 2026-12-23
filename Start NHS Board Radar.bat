@echo off
rem Double-click to open NHS Board Radar in your web browser. The first time, it sets itself up.
rem Keep this window open while you use it; close the window to stop.
setlocal
title NHS Board Radar
cd /d "%~dp0"
set PYTHONUTF8=1
set "PATH=%~dp0tools;%USERPROFILE%\.local\bin;%PATH%"

curl -s -f -o nul --max-time 2 http://localhost:8501/_stcore/health >nul 2>nul
if not errorlevel 1 (
  echo NHS Board Radar is already running. Opening it in your browser.
  start "" http://localhost:8501
  exit /b 0
)

rem Set-up leaves a note of where it ran, so a new copy or a moved folder is set up again.
set "READY="
if exist ".venv\ready.txt" set /p READY=<".venv\ready.txt"
if /i not "%READY%"=="%CD%" (
  set NBR_FROM_START=1
  call "Set up NHS Board Radar.bat"
  if errorlevel 1 exit /b 1
)

echo Starting NHS Board Radar. Your browser will open in a few seconds.
echo Keep this window open while you use it. To stop, close this window.
echo.
uv run streamlit run dashboard/app.py --server.port 8501 --server.address localhost
pause
exit /b 0
