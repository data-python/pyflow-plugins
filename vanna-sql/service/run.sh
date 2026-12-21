#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="${VANNA_HOME:-${PYFLOW_HOME:-$HOME/.pyflow}/plugin_services/vanna-sql}"
RUN_DIR=""
if [ -x "$RUNTIME/.venv/bin/python" ]; then
  RUN_DIR="$RUNTIME"
elif [ -x "$DIR/.venv/bin/python" ]; then
  RUN_DIR="$DIR"
fi
if [ -z "$RUN_DIR" ]; then
  echo "Vanna 服务尚未安装：请先运行 _plugins/vanna-sql/service/install.sh"
  exit 1
fi
cd "$RUN_DIR"
exec .venv/bin/python server.py
