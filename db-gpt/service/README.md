# DB-GPT 本地服务插件

- 本目录与前端页面同属 `_plugins/db-gpt/`，复制/导入插件目录会同时带上前后端。
- `service.json` 是受管服务清单：默认 `http://127.0.0.1:5670/`，健康检查 `/`。
- Linux/macOS 可选执行 `bash install.sh`，会在
  `${PYFLOW_HOME:-~/.pyflow}/plugin_services/db-gpt/` 创建 `.venv` 并安装
  `dbgpt-app==0.8.2`（需要 Python 3.10/3.11，避免旧版 aiohttp 在 3.12 下编译失败）。
- Windows 桌面端通过“安装服务”下载内置 Python 运行时与依赖的离线包，不需要系统 Python。
- 安装后 `.env` 默认带占位 `OPENAI_API_KEY=sk-placeholder`，便于直接启动验证界面；真正提问前
  请把运行目录 `.env` 里的 `OPENAI_API_KEY` 换成真实 Key（必要时改 `OPENAI_API_BASE` 与模型名）。
- 页面运行后直接内嵌本机 DB-GPT Web UI；不复制上游源码进 pyflow。
