#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="${VANNA_HOME:-${PYFLOW_HOME:-$HOME/.pyflow}/plugin_services/vanna-sql}"
mkdir -p "$RUNTIME"
cp "$DIR/service.json" "$DIR/run.sh" "$DIR/server.py" "$DIR/.env.example" "$RUNTIME/"
chmod +x "$RUNTIME/run.sh"

cd "$RUNTIME"
if [ ! -x ".venv/bin/python" ]; then
  PYTHON_BIN="${PYTHON_BIN:-python3}"
  "$PYTHON_BIN" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  if [ -n "${VANNA_SRC:-}" ] && [ -d "$VANNA_SRC" ]; then
    .venv/bin/python -m pip install -e "$VANNA_SRC[servers,openai,mysql]"
  else
    # 固定到 2.0.2；GitHub 上游已归档，PyPI 包仍在
    .venv/bin/python -m pip install "vanna[servers,openai,mysql]==2.0.2"
  fi
fi

mkdir -p data
if [ ! -f data/Chinook.sqlite ]; then
  curl -fL --max-time 60 https://vanna.ai/Chinook.sqlite -o data/Chinook.sqlite || true
fi
echo "Vanna 服务插件安装完成：$RUNTIME"
