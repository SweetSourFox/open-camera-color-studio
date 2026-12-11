#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=================================================================="
echo "  Open Camera Color Studio (3D LUT + Universal Nikon .NP3)"
echo "  100% Offline Local Darkroom Workbench (No External CDN)"
echo "=================================================================="

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "[ERROR] python3 not found in PATH." >&2
  exit 1
fi

if ! "$PY" -c "import numpy, scipy, PIL, matplotlib" >/dev/null 2>&1; then
  echo "[SETUP] Installing Python dependencies from requirements.txt ..."
  "$PY" -m pip install -r requirements.txt
fi

exec "$PY" gui_server.py --host 127.0.0.1 --port "${PORT:-8765}" --open "$@"
