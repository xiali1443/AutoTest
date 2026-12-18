#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHON_BIN="${PYTHON_BIN:-python3}"
if [[ ! -x .venv/bin/python ]]; then "$PYTHON_BIN" -m venv .venv; fi
.venv/bin/python -m pip install -r backend/requirements.txt -r engine/requirements.txt -r backend/requirements-dev.txt -r engine/requirements-dev.txt
(cd frontend && npm ci)
echo "依赖安装完成。运行 bash scripts/run-local.sh"
