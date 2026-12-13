#!/bin/bash
# Double-click to open the NHS Board Radar dashboard in your web browser.
# Keep this window open while you use it; close the window to stop NHS Board Radar.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if ! command -v uv >/dev/null 2>&1 || [ ! -d .venv ]; then
  echo "NHS Board Radar has not been set up on this Mac yet."
  echo "Double-click 'Set up NHS Board Radar.command' first, then come back to this file."
  echo
  read -r -p "Press Return to close this window. "
  exit 1
fi

if curl -s -o /dev/null --max-time 2 http://localhost:8501; then
  echo "NHS Board Radar is already running. Opening it in your browser."
  open http://localhost:8501
  exit 0
fi

echo "Starting NHS Board Radar. Your browser will open in a few seconds."
echo "Keep this window open while you use it. To stop, close this window."
echo
uv run streamlit run dashboard/app.py --server.port 8501 --server.address localhost
