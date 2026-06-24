#!/usr/bin/env bash
# Create and seed the SQLite database (15 customers, 32 orders).
set -e
cd "$(dirname "$0")/../backend"

PY=".venv/Scripts/python.exe"
[ -x "$PY" ] || PY=".venv/bin/python"
[ -x "$PY" ] || PY="python"

"$PY" -m app.seed "$@"
