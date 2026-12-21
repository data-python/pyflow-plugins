#!/usr/bin/env python3
"""WrenAI 本地 MCP 启动器：准备 DuckDB 样例、构建 MDL，再启动 Streamable HTTP MCP。"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / 'project'
WREN_HOME = Path(os.environ.get('WREN_HOME') or ROOT / '.wren')
DATA_DIR = ROOT / 'data'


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


def ensure_sample():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    WREN_HOME.mkdir(parents=True, exist_ok=True)
    db_path = DATA_DIR / 'sample.duckdb'
    if not db_path.is_file():
        import duckdb

        con = duckdb.connect(str(db_path))
        con.execute(
            'CREATE TABLE IF NOT EXISTS orders ('
            'order_id INTEGER, customer_name VARCHAR, amount DOUBLE, status VARCHAR)'
        )
        con.execute(
            "INSERT INTO orders VALUES "
            "(1, 'Alice', 120.5, 'paid'), (2, 'Bob', 80.0, 'paid'), "
            "(3, 'Carol', 42.0, 'pending'), (4, 'Dave', 210.0, 'paid')"
        )
        con.close()
    conn_file = WREN_HOME / 'connection_info.json'
    if not conn_file.is_file():
        conn_file.write_text(
            json.dumps(
                {'datasource': 'duckdb', 'url': str(DATA_DIR), 'format': 'duckdb'},
                ensure_ascii=False,
                indent=2,
            ) + '\n',
            encoding='utf-8',
        )


def build_project():
    cmd = [
        sys.executable,
        '-c',
        'from wren.cli import app; app()',
        'context',
        'build',
        '--path',
        str(PROJECT),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def serve():
    port = os.environ.get('WREN_PORT') or '8080'
    host = os.environ.get('WREN_HOST') or '127.0.0.1'
    sys.argv = [
        'wren',
        'serve',
        'mcp',
        '--transport',
        'http',
        '--host',
        host,
        '--port',
        str(port),
        '--project',
        str(PROJECT),
        '--quiet',
    ]
    from wren.cli import app

    app()


if __name__ == '__main__':
    load_env(ROOT / '.env')
    os.environ['WREN_HOME'] = str(WREN_HOME)
    ensure_sample()
    build_project()
    serve()
