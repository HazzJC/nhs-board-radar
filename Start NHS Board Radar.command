#!/bin/bash
# Double-click to open NHS Board Radar in your web browser. The first time, it sets itself up.
# Keep this window open while you use it; close the window to stop NHS Board Radar.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if curl -s -o /dev/null --max-time 2 http://localhost:8501; then
  echo "NHS Board Radar is already running. Opening it in your browser."
  open http://localhost:8501
  exit 0
fi

# Set-up leaves a note of where it ran, so a new copy or a moved folder is set up again.
if ! command -v uv >/dev/null 2>&1 || [ "$(cat .venv/ready.txt 2>/dev/null)" != "$(pwd)" ]; then
  NBR_FROM_START=1 /bin/bash "Set up NHS Board Radar.command" || exit 1
fi

echo "Starting NHS Board Radar. Your browser will open in a few seconds."
echo "Keep this window open while you use it. To stop, close this window."
echo
uv run streamlit run dashboard/app.py --server.port 8501 --server.address localhost
