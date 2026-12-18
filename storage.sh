#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ -x backend/.venv/bin/python ]] || { echo 'Run bash install.sh first';exit 1; }
cd backend
exec .venv/bin/python storage_setup.py "$@"
