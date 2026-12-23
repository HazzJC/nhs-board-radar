@echo off
rem Double-click to open the NHS Board Radar dashboard in your web browser.
rem Keep this window open while you use it; close the window to stop.
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set "PATH=%USERPROFILE%\.local\bin;%PATH%"

where uv >nul 2>nul
if errorlevel 1 goto notready
if not exist ".venv" goto notready

echo Starting NHS Board Radar. Your browser will open in a few seconds.
echo Keep this window open while you use it. To stop, close this window.
echo.
uv run streamlit run dashboard/app.py --server.port 8501 --server.address localhost
pause
exit /b 0

:notready
echo NHS Board Radar has not been set up on this PC yet.
echo Double-click "Set up NHS Board Radar.bat" first, then come back to this file.
echo.
pause
exit /b 1
