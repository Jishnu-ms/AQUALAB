#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"
PY="$ROOT/backend/.venv/bin/python"
if [[ ! -x "$PY" || ! -f frontend/dist/index.html ]]; then echo 'Run bash install.sh first'; exit 1; fi
case "${1:-demo}" in
 demo) export DEMO=true STATION_KEY='' GEMINI_API_KEY='' LLM_MODEL='' YOLO_API_URL=http://127.0.0.1:8001;;
 live) export DEMO=false AQUALAB_ENV="$HOME/.config/aqualab/station.env"
       [[ -r "$AQUALAB_ENV" ]] || { echo 'Run bash setup.sh first'; exit 1; };;
 *) echo "Use bash start.sh demo or bash start.sh live"; exit 2;;
esac
pids=()
finish(){ for p in "${pids[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap finish EXIT
trap 'exit 0' INT TERM
"$PY" -m uvicorn server:app --app-dir vision --port 8001 &
pids+=($!)
(cd backend && exec "$PY" -m uvicorn app.main:app --port 8000) &
pids+=($!)
(cd frontend && exec node node_modules/vite/bin/vite.js preview --port 5174 --strictPort) &
pids+=($!)
echo "AquaLab • ${1:-demo} • http://localhost:5174 • wait for both API startup messages"
wait -n
