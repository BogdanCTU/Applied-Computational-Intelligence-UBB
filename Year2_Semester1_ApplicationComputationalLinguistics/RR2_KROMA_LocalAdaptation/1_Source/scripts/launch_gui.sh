#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if [[ -x ".venv/bin/python" ]]; then
  exec ".venv/bin/python" -m 1_Source.gui "$@"
elif [[ -x ".venv/Scripts/python.exe" ]]; then
  exec ".venv/Scripts/python.exe" -m 1_Source.gui "$@"
else
  echo "Virtual environment not found under .venv/. Run ./1_Source/scripts/setup.sh first." >&2
  exit 1
fi
