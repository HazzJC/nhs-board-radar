#!/bin/bash
# Installs everything NHS Board Radar needs, inside this folder and your own user account. The Start file runs
# this by itself the first time. Double-click it to repair an installation; it is safe to run again and does
# not need an administrator password.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
stop() { echo; echo "SET-UP DID NOT FINISH: $1"; echo "Nothing is broken. Fix the point above and double-click this file again."; echo; read -r -p "Press Return to close this window. "; exit 1; }

echo "Setting up NHS Board Radar in: $(pwd)"
echo "This happens once and takes a few minutes. Lots of text will scroll past; that is normal."
echo
[ "$(uname)" = "Darwin" ] || stop "NHS Board Radar is built for a Mac."

echo "Step 1 of 4: the tool that manages Python (uv)"
if ! command -v uv >/dev/null 2>&1; then
  echo "  Not installed yet. Downloading it from astral.sh (the publisher) ..."
  curl -LsSf https://astral.sh/uv/install.sh | sh || stop "uv could not be downloaded. Check the internet connection."
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || stop "uv was installed but cannot be found. Close this window, open the file again."
echo "  Ready: $(uv --version)"

echo "Step 2 of 4: Python and the libraries NHS Board Radar uses (a few minutes the first time)"
uv sync || stop "The libraries could not be installed. Check the internet connection."

echo "Step 3 of 4: the built-in browser used for the few NHS sites that need one"
uv run playwright install chromium || echo "  Could not install it. NHS Board Radar still works; a few sites will be skipped until this succeeds."

echo "Step 4 of 4: checking the organisation list and the database"
uv run papers registry sync || stop "The organisation list could not be loaded."
uv run papers status >/dev/null 2>&1

pwd > .venv/ready.txt
echo
echo "ALL DONE."
echo
[ -n "$NBR_FROM_START" ] && exit 0
echo "To use NHS Board Radar, double-click 'Start NHS Board Radar.command'."
echo
read -r -p "Press Return to close this window. "
