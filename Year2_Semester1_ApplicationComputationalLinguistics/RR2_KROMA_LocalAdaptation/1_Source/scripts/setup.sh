#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

find_venv_python() {
  if [[ -x ".venv/bin/python" ]]; then
    echo ".venv/bin/python"
  elif [[ -x ".venv/Scripts/python.exe" ]]; then
    echo ".venv/Scripts/python.exe"
  else
    return 1
  fi
}

if command -v uv >/dev/null 2>&1; then
  uv venv --python 3.13 .venv
  VENV_PY="$(find_venv_python)"
  uv pip install --python "$VENV_PY" -r requirements.txt
else
  PY_BIN=""
  if command -v python3.13 >/dev/null 2>&1; then
    PY_BIN="python3.13"
  elif command -v python3 >/dev/null 2>&1 && python3 -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 13) else 1)" >/dev/null 2>&1; then
    PY_BIN="python3"
  elif command -v python >/dev/null 2>&1 && python -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 13) else 1)" >/dev/null 2>&1; then
    PY_BIN="python"
  else
    echo "Install uv or Python 3.13 first: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
  fi
  if ! find_venv_python >/dev/null 2>&1; then
    "$PY_BIN" -m venv .venv
  fi
  VENV_PY="$(find_venv_python)"
  "$VENV_PY" -m pip install -r requirements.txt
fi

echo "Local LLM Ontology Matching environment (Python 3.13) is ready."
if [[ -f ".venv/Scripts/activate" ]]; then
  echo "Activate it with: source .venv/Scripts/activate"
else
  echo "Activate it with: source .venv/bin/activate"
fi
echo "Run CLI with: $VENV_PY -m 1_Source.application.cli --help"
echo "Launch GUI with: ./1_Source/scripts/launch_gui.sh"
