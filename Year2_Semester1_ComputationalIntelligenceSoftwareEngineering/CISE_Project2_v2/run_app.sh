#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_PYTHON="$SCRIPT_DIR/.venv/bin/python"
APP_PATH="$SCRIPT_DIR/1_Source/application/app.py"

PORT="${STREAMLIT_SERVER_PORT:-8501}"
HEADLESS=false

while [[ $# -gt 0 ]]; do
  case "$1" in
    --port)
      PORT="${2:-8501}"
      shift 2
      ;;
    --headless)
      HEADLESS=true
      shift
      ;;
    [0-9]*)
      PORT="$1"
      shift
      ;;
    *)
      echo "Usage: ./run_app.sh [--port PORT | PORT] [--headless]" >&2
      exit 1
      ;;
  esac
done

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "Error: Project virtual environment not found at: $VENV_PYTHON" >&2
  echo "Create it with Python 3.13 and install dependencies before launching:" >&2
  echo "  python3.13 -m venv .venv" >&2
  echo "  .venv/bin/pip install -r requirements.txt" >&2
  echo "  echo \"\$(pwd)/1_Source\" > .venv/lib/python3.13/site-packages/cise_project_source.pth" >&2
  exit 1
fi

if [[ ! -f "$APP_PATH" ]]; then
  echo "Error: Streamlit entry point not found at: $APP_PATH" >&2
  exit 1
fi

echo "Launching C# Bug Detection Classifier at http://127.0.0.1:${PORT}"

if [[ "$HEADLESS" == "true" ]]; then
  exec "$VENV_PYTHON" -m streamlit run "$APP_PATH" --server.port "$PORT" --server.address 127.0.0.1 --server.headless true
else
  exec "$VENV_PYTHON" -m streamlit run "$APP_PATH" --server.port "$PORT" --server.address 127.0.0.1
fi
