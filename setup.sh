#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/backend"
.venv/bin/python configure.py
