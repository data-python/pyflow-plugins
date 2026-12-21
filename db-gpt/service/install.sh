#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="${DBGPT_HOME:-${PYFLOW_HOME:-$HOME/.pyflow}/plugin_services/db-gpt}"
mkdir -p "$RUNTIME"
cp "$DIR/service.json" "$DIR/run.sh" "$DIR/server.py" "$DIR/.env.example" "$RUNTIME/"
[ -f "$RUNTIME/config.toml" ] || cp "$DIR/config.toml" "$RUNTIME/config.toml"
[ -f "$RUNTIME/.env" ] || cp "$DIR/.env.example" "$RUNTIME/.env"
chmod +x "$RUNTIME/run.sh"
mkdir -p "$RUNTIME/pilot/meta_data" "$RUNTIME/pilot/data" "$RUNTIME/logs"

cd "$RUNTIME"
if [ ! -x ".venv/bin/python" ]; then
  PYTHON_BIN="${PYTHON_BIN:-python3}"
  "$PYTHON_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] in ((3, 10), (3, 11)) else 1)' \
    || { echo "DB-GPT 0.8.2 依赖 aiohttp==3.8.4，请使用 Python 3.10 或 3.11 安装（当前 $($PYTHON_BIN --version 2>&1)）"; exit 1; }
  "$PYTHON_BIN" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  # 固定经过验证的组合：dbgpt-app 0.8.2 在 pydantic >=2.11 / cachetools 8 下会导入失败，
  # mcp 2.x 也要求 pydantic >=2.12，因此一并固定。
  .venv/bin/python -m pip install \
    "dbgpt-app==0.8.2" \
    "pydantic==2.11.7" \
    "pydantic-core==2.33.2" \
    "mcp==1.9.4" \
    "cachetools==5.5.2"
fi
echo "DB-GPT 服务插件安装完成：$RUNTIME"
echo "请编辑 $RUNTIME/.env 配置模型 API Key 后再启动服务"
