#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/backend"
exec .venv/bin/python -m simulator.boat_simulator "$@"
