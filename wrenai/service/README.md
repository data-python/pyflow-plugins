# WrenAI 本地服务插件

- 本目录与前端页面同属 `_plugins/wrenai/`，复制/导入插件目录会同时带上前后端。
- `service.json` 是受管服务清单：默认 `http://127.0.0.1:8080/mcp`，健康检查 `/mcp`
  接受 `200/400/405/406`（Streamable HTTP MCP 对普通 GET 返回 406 属正常）。
- Linux/macOS 可选执行 `bash install.sh`，会在
  `${PYFLOW_HOME:-~/.pyflow}/plugin_services/wrenai/` 创建 `.venv` 并安装
  `wrenai[mcp]==0.19.0`（需要 Python 3.11.5+）。
- 安装包内置样例 DuckDB 数据库与 Wren 项目；启动时自动生成 MDL 并启动本地 MCP 服务。
- 只使用 WrenAI 主分支 Apache-2.0 路径（CLI / SDK / MCP），不包含旧版 `legacy/v1` 的
  AGPL-3.0 GenBI 界面。WrenAI 主分支当前没有 Web 对话界面，因此页面负责管理本地服务
  与展示 MCP 地址，不内嵌 iframe。
