#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Vanna 本地服务插件入口。

不修改 Vanna 源码：按配置创建 Agent，注册 Vanna 自带的 FastAPI 对话接口，
并用随服务包分发的本地页面（ui.html）替代官方 CDN 页面，避免离线或 CDN
不可用时无法打开。

- 未配置 VANNA_DB_HOST 时用 Vanna 内置 MockLlmService（便于验证启动链路）
- 配置 VANNA_DB_HOST / VANNA_DB_NAME / VANNA_DB_USER / VANNA_DB_PASSWORD 后接 MySQL
- 模型走 OpenAI 兼容接口：OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL
"""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent


def _load_env(path):
    if not path.is_file():
        return
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip('"').strip("'")


_load_env(BASE / '.env')


class _LocalUserResolver:
    """单机服务只有一个本机用户，不需要登录。"""

    async def resolve_user(self, request_context):
        from vanna.core.user import User

        return User(id='local', username='local', email='local@example.com')


def _build_agent(llm_service, tool_registry=None):
    from vanna import Agent, AgentConfig
    from vanna.core.registry import ToolRegistry
    from vanna.integrations.local.agent_memory import DemoAgentMemory

    return Agent(
        llm_service=llm_service,
        tool_registry=tool_registry or ToolRegistry(),
        user_resolver=_LocalUserResolver(),
        agent_memory=DemoAgentMemory(),
        config=AgentConfig(stream_responses=False),
    )


def _mock_agent():
    from vanna import MockLlmService

    return _build_agent(
        MockLlmService(
            response_content='Vanna 服务已启动。配置 VANNA_DB_* 与 OPENAI_API_KEY 后即可用自然语言查询数据库。'
        )
    )


def _mysql_agent():
    from vanna.core.registry import ToolRegistry
    from vanna.integrations.mysql import MySQLRunner
    from vanna.integrations.openai import OpenAILlmService
    from vanna.tools import LocalFileSystem, RunSqlTool

    llm = OpenAILlmService(model=os.getenv('OPENAI_MODEL', 'gpt-4o-mini'))
    runner = MySQLRunner(
        host=os.environ['VANNA_DB_HOST'],
        database=os.environ['VANNA_DB_NAME'],
        user=os.environ['VANNA_DB_USER'],
        password=os.environ.get('VANNA_DB_PASSWORD', ''),
        port=int(os.getenv('VANNA_DB_PORT', '3306')),
    )
    registry = ToolRegistry()
    registry.register(
        RunSqlTool(
            sql_runner=runner,
            file_system=LocalFileSystem(working_directory=str(BASE / 'data')),
        )
    )
    return _build_agent(llm, registry)


def _read_ui():
    return (BASE / 'ui.html').read_text(encoding='utf-8')


def create_app(agent):
    """创建 FastAPI 应用：复用 Vanna 官方对话路由，页面完全本地托管。"""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import HTMLResponse
    from vanna.servers.base import ChatHandler
    from vanna.servers.fastapi.routes import register_chat_routes

    app = FastAPI(title='Vanna Agents API', version='0.2.0')
    app.add_middleware(
        CORSMiddleware,
        allow_origins=['*'],
        allow_credentials=True,
        allow_methods=['*'],
        allow_headers=['*'],
    )

    # 注册 Vanna 官方 /api/vanna/v2/* 对话路由；其自带的 GET / 会引用外部 CDN，
    # 这里移除后改为返回随包分发的本地页面。
    register_chat_routes(app, ChatHandler(agent), {'dev_mode': False, 'api_base_url': ''})
    app.router.routes[:] = [
        route for route in app.router.routes if getattr(route, 'path', None) != '/'
    ]

    @app.get('/', response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        return HTMLResponse(_read_ui(), headers={'Cache-Control': 'no-store'})

    @app.get('/health')
    async def health() -> dict:
        return {'status': 'healthy', 'service': 'vanna', 'ui': 'local'}

    return app


def main():
    import uvicorn

    agent = _mysql_agent() if os.getenv('VANNA_DB_HOST') else _mock_agent()
    app = create_app(agent)
    host = os.getenv('VANNA_HOST', '127.0.0.1')
    port = int(os.getenv('VANNA_PORT', '8787'))
    print(f'[vanna] listening on http://{host}:{port}', flush=True)
    uvicorn.run(app, host=host, port=port, log_level='info')


if __name__ == '__main__':
    main()
