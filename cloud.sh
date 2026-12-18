#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
exec backend/.venv/bin/python backend/cloud_setup.py
