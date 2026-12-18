#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .venv/bin/python || ! -d frontend/node_modules ]]; then
  echo "请先运行 bash scripts/bootstrap.sh" >&2; exit 1
fi
export PYTHONPATH="$(pwd)/backend:$(pwd)${PYTHONPATH:+:$PYTHONPATH}"
export AUTOTEST_DEMO="${AUTOTEST_DEMO:-1}" ENGINE_MODE="${ENGINE_MODE:-real}" QUEUE_MODE="${QUEUE_MODE:-local}"
export VITE_PROXY_TARGET="${VITE_PROXY_TARGET:-http://127.0.0.1:8000}"
backend_pid=""; frontend_pid=""
cleanup() {
  [[ -z "$backend_pid" ]] || kill "$backend_pid" 2>/dev/null || true
  [[ -z "$frontend_pid" ]] || kill "$frontend_pid" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level warning --no-access-log &
backend_pid=$!
(cd frontend && exec npm run dev -- --host 127.0.0.1 --port 5173) &
frontend_pid=$!
printf "\nAutoTest: http://localhost:5173 · API: http://localhost:8000/docs\nCtrl+C 结束本地服务。\n"
while kill -0 "$backend_pid" 2>/dev/null && kill -0 "$frontend_pid" 2>/dev/null; do sleep 1; done
echo "某项服务退出。请查看上方日志。" >&2
exit 1
