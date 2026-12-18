#!/usr/bin/env bash
# Standalone listener for the hosted station. No backend or Node installation needed.
set -euo pipefail
cd "$(dirname "$0")"
python="backend/.venv/bin/python"
if [[ ! -x "$python" ]] || ! "$python" -c 'import httpx, PIL, dotenv' 2>/dev/null; then
    envdir="${XDG_CACHE_HOME:-$HOME/.cache}/aqualab/simulator"
    python="$envdir/bin/python"
    if [[ ! -x "$python" ]]; then
        python3 -m venv "$envdir"
    fi
    if ! "$python" -c 'import httpx, PIL, dotenv' 2>/dev/null; then
        "$python" -m pip install 'httpx>=0.27,<1' 'pillow>=11,<14' 'python-dotenv>=1,<2'
    fi
fi
exec "$python" backend/simulator/boat_simulator.py --auto \
    --backend https://aqualab-jishnu.onrender.com --speed 2 --frames "$PWD/test-images" "$@"
