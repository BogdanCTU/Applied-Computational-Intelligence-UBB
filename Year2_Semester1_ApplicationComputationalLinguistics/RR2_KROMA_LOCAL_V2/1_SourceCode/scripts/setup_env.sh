#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

if ! command -v uv >/dev/null 2>&1; then
  echo "Error: uv is required. Install from https://docs.astral.sh/uv/getting-started/installation/"
  exit 1
fi

uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
echo "Environment ready. Activate with: source .venv/bin/activate"
