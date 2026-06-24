#!/usr/bin/env bash
# Run every demo scenario + prompt-injection attack through the agent and print a table.
set -e
cd "$(dirname "$0")/../backend"

PY=".venv/Scripts/python.exe"
[ -x "$PY" ] || PY=".venv/bin/python"
[ -x "$PY" ] || PY="python"

LOG_LEVEL="${LOG_LEVEL:-ERROR}" "$PY" -m app.demo
