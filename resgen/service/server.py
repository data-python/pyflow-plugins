#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""资源代码生成归档插件的本地服务入口。

界面与接口都跑在 127.0.0.1；界面是 ui/ 下的构建产物，接口复用归档的
p33_resgen / p33_mysql_exec 模块。数据仍落在 ~/.pyflow（可通过 PYFLOW_HOME 覆盖）。
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / 'lib'))

import p33_resgen as resgen  # noqa: E402
from samples import p33_mysql_exec as mysql_exec  # noqa: E402

HOST = '127.0.0.1'
PORT = int(os.environ.get('RESGEN_PORT') or 8791)
UI_DIR = BASE / 'ui'
MAX_BODY_BYTES = 32 * 1024 * 1024

MIME_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.mjs': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.ico': 'image/x-icon',
    '.woff2': 'font/woff2',
}


def handle_api(path, payload=None):
    payload = payload if isinstance(payload, dict) else {}
    if path == '/api/resGen':
        return resgen.dispatch(payload.get('action'), payload.get('payload') or {})
    if path == '/api/mysqlProfiles':
        return mysql_exec.list_profiles()
    if path == '/api/mysqlTest':
        return mysql_exec.test(payload)
    if path == '/api/mysqlProfileSave':
        return mysql_exec.save_profile(payload)
    if path == '/api/mysqlProfileDelete':
        return mysql_exec.delete_profile(payload.get('id'))
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = 'PyFlowResGen/0.1'

    def log_message(self, fmt, *args):
        sys.stderr.write('[resgen] ' + (fmt % args) + '\n')

    def _send(self, status, body=b'', content_type='application/json; charset=utf-8'):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, data):
        self._send(status, json.dumps(data, ensure_ascii=False).encode('utf-8'))

    def _static(self, raw_path):
        rel = raw_path.split('?', 1)[0].lstrip('/')
        if not rel:
            rel = 'index.html'
        target = (UI_DIR / rel).resolve()
        if UI_DIR.resolve() not in target.parents and target != UI_DIR.resolve():
            self._send(403, b'forbidden', 'text/plain; charset=utf-8')
            return
        if target.is_dir():
            target = target / 'index.html'
        if not target.is_file():
            if rel == 'index.html':
                hint = '资源代码生成 UI 尚未构建：请先运行 node _plugins/build_ui.mjs --id resgen\n'
                self._send(503, hint.encode('utf-8'), 'text/plain; charset=utf-8')
            else:
                self._send(404, b'not found', 'text/plain; charset=utf-8')
            return
        body = target.read_bytes()
        ctype = MIME_TYPES.get(target.suffix.lower(), 'application/octet-stream')
        self._send(200, body, ctype)

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/health':
            self._json(200, {'ok': True, 'service': 'resgen'})
            return
        if path.startswith('/api/'):
            self._json(404, {'ok': False, 'kind': 'not_found', 'message': '未知接口'})
            return
        self._static(self.path)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Headers', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,OPTIONS')
        self.end_headers()

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY_BYTES:
            self._json(413, {'ok': False, 'kind': 'invalid', 'message': '请求体过大'})
            return
        raw = self.rfile.read(length) if length else b'{}'
        try:
            payload = json.loads(raw.decode('utf-8') or '{}')
        except (UnicodeDecodeError, ValueError):
            self._json(400, {'ok': False, 'kind': 'invalid', 'message': '请求体不是合法 JSON'})
            return
        result = handle_api(path, payload)
        if result is None:
            self._json(404, {'ok': False, 'kind': 'not_found', 'message': '未知接口'})
            return
        self._json(200, result)


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f'[resgen] http://{HOST}:{PORT}/  ui={UI_DIR}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()