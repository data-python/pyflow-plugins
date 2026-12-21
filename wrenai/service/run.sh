#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="${WRENAI_HOME:-${PYFLOW_HOME:-$HOME/.pyflow}/plugin_services/wrenai}"
RUN_DIR=""
if [ -x "$RUNTIME/.venv/bin/python" ] && [ -f "$RUNTIME/server.py" ]; then
  RUN_DIR="$RUNTIME"
elif [ -x "$DIR/.venv/bin/python" ] && [ -f "$DIR/server.py" ]; then
  RUN_DIR="$DIR"
fi
if [ -z "$RUN_DIR" ]; then
  echo "WrenAI 服务尚未安装：请先运行 _plugins/wrenai/service/install.sh"
  exit 1
fi
cd "$RUN_DIR"
exec .venv/bin/python server.py
