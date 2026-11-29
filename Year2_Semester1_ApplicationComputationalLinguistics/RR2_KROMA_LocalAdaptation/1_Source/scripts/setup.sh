#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if ! command -v uv >/dev/null 2>&1; then
  echo "Install uv first: https://docs.astral.sh/uv/getting-started/installation/"
  exit 1
fi

uv venv --python 3.13
source .venv/bin/activate
uv pip install -r requirements.txt

echo "Local LLM Ontology Matching environment (Python 3.13) is ready."
echo "Activate it with: source .venv/bin/activate"
echo "Run CLI with: python -m 1_Source.application.cli --help"
echo "Launch GUI with: ./1_Source/scripts/launch_gui.sh"
