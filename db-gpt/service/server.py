#!/usr/bin/env python3
"""DB-GPT 本地服务启动器：读取同目录 .env，再用 config.toml 拉起 webserver。"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load_env(path):
    if not path.is_file():
        return
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        if not key or key in os.environ:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        os.environ[key] = value


load_env(ROOT / '.env')
os.environ.setdefault('DBGPT_LANG', 'zh')
if not os.environ.get('EMBEDDING_MODEL_API_URL') and os.environ.get('OPENAI_API_BASE'):
    os.environ['EMBEDDING_MODEL_API_URL'] = (
        os.environ['OPENAI_API_BASE'].rstrip('/') + '/embeddings'
    )
os.chdir(ROOT)
for folder in (ROOT / 'pilot' / 'meta_data', ROOT / 'pilot' / 'data', ROOT / 'logs'):
    folder.mkdir(parents=True, exist_ok=True)

from dbgpt_app.dbgpt_server import run_webserver  # noqa: E402

if __name__ == '__main__':
    run_webserver(str(ROOT / 'config.toml'))
