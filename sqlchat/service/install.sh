#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="${SQLCHAT_HOME:-${PYFLOW_HOME:-$HOME/.pyflow}/plugin_services/sqlchat}"
mkdir -p "$RUNTIME"
cp "$DIR/service.json" "$DIR/run.sh" "$RUNTIME/"
chmod +x "$RUNTIME/run.sh"

if [ ! -f "$RUNTIME/app/package.json" ]; then
  if [ -n "${SQLCHAT_SRC:-}" ] && [ -d "$SQLCHAT_SRC" ]; then
    cp -R "$SQLCHAT_SRC" "$RUNTIME/app"
  else
    git clone --depth 1 https://github.com/sqlchat/sqlchat.git "$RUNTIME/app"
  fi
fi
if [ ! -f "$RUNTIME/app/.env.nodb" ]; then
  cp "$DIR/.env.nodb.example" "$RUNTIME/app/.env.nodb"
fi
cd "$RUNTIME/app"
pnpm install --frozen-lockfile
echo "SQLChat 服务插件安装完成：$RUNTIME"
