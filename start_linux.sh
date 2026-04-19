#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

export NEUROSCHED_HOST="${NEUROSCHED_HOST:-127.0.0.1}"
export NEUROSCHED_PORT="${NEUROSCHED_PORT:-8000}"
PYTHON="${PYTHON:-python3}"

echo "Checking Linux dependencies..."
if ! command -v xdotool &> /dev/null && ! command -v wmctrl &> /dev/null; then
    echo "WARNING: Neither 'xdotool' nor 'wmctrl' found."
    echo "Active window detection will be limited. Suggested: sudo apt install xdotool"
fi

echo "Installing/Updating Python requirements..."
"$PYTHON" -m pip install -r requirements.txt --quiet --disable-pip-version-check || echo "Warning: pip install failed; you may need to install dependencies manually."

echo ""
echo "Starting NeuroSched AI on http://${NEUROSCHED_HOST}:${NEUROSCHED_PORT}"
if [ "$EUID" -ne 0 ]; then
    echo "NOTE: Not running as root. CPU/RAM limiting (cgroups) will be disabled."
    echo "To enable full control: sudo ./start_linux.sh"
    echo ""
fi

exec "$PYTHON" backend.py
