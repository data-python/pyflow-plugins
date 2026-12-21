#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="${WRENAI_HOME:-${PYFLOW_HOME:-$HOME/.pyflow}/plugin_services/wrenai}"
mkdir -p "$RUNTIME"
cp "$DIR/service.json" "$DIR/run.sh" "$DIR/server.py" "$DIR/.env.example" "$RUNTIME/"
[ -f "$RUNTIME/.env" ] || cp "$DIR/.env.example" "$RUNTIME/.env"
if [ ! -d "$RUNTIME/project" ]; then
  cp -R "$DIR/project" "$RUNTIME/project"
fi
mkdir -p "$RUNTIME/data" "$RUNTIME/.wren"
chmod +x "$RUNTIME/run.sh"

cd "$RUNTIME"
if [ ! -x ".venv/bin/python" ]; then
  PYTHON_BIN="${PYTHON_BIN:-python3}"
  "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11, 5) else 1)' \
    || { echo "WrenAI 需要 Python 3.11.5 及以上（当前 $($PYTHON_BIN --version 2>&1)）"; exit 1; }
  "$PYTHON_BIN" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  # 主分支 Apache-2.0 路径：CLI + MCP 服务；不包含 legacy/v1 AGPL 界面
  .venv/bin/python -m pip install "wrenai[mcp]==0.19.0"
fi
echo "WrenAI 服务插件安装完成：$RUNTIME"
echo "本地 MCP 地址：http://127.0.0.1:${WREN_PORT:-8080}/mcp"
