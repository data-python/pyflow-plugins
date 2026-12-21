#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="${PYFLOW_PLUGIN_PYTHON:-}"
if [ -z "$PY" ]; then
  if [ -x "$DIR/.venv/bin/python" ]; then
    PY="$DIR/.venv/bin/python"
  elif [ -x "$DIR/runtime/python.exe" ]; then
    PY="$DIR/runtime/python.exe"
  else
    PY="python3"
  fi
fi
cd "$DIR"
exec "$PY" server.py