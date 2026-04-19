#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

export NEUROSCHED_HOST="${NEUROSCHED_HOST:-127.0.0.1}"
export NEUROSCHED_PORT="${NEUROSCHED_PORT:-8000}"

echo "Starting NeuroSched AI on http://${NEUROSCHED_HOST}:${NEUROSCHED_PORT}"
echo "Tip: use sudo only when you want stronger live OS scheduling changes."
exec "${PYTHON:-python3}" backend.py
