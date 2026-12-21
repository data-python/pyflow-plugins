#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="${SQLCHAT_HOME:-${PYFLOW_HOME:-$HOME/.pyflow}/plugin_services/sqlchat}"
APP=""
if [ -d "$DIR/app/node_modules" ]; then
  APP="$DIR/app"
elif [ -d "$RUNTIME/app/node_modules" ]; then
  APP="$RUNTIME/app"
fi
if [ -z "$APP" ]; then
  echo "SQLChat 服务尚未安装：请先运行 _plugins/sqlchat/service/install.sh"
  exit 1
fi
cd "$APP"
PORT="${SQLCHAT_PORT:-3001}" exec pnpm nodb
