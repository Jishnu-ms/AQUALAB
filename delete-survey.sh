#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/backend"
export AQUALAB_ENV="$HOME/.config/aqualab/station.env" DEMO=false
exec .venv/bin/python delete_survey.py "$@"
