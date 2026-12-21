# Vanna 服务插件（预置）

- 上游：[vanna-ai/vanna](https://github.com/vanna-ai/vanna)，MIT（2.0.2，上游仓库已归档）
- 形态：独立本地服务，监听 `127.0.0.1:8787`；pyflow 只保存 `service.json` 清单并用它启停，不包含 Vanna 源码
- 接口：`GET /health`、`/api/vanna/v2/chat_*`；`GET /` 返回随包分发的本地聊天页面 `ui.html`（不依赖外部 CDN）

## 安装与配置

```bash
bash _plugins/vanna-sql/service/install.sh
mkdir -p "$HOME/.pyflow/plugin_services/vanna-sql"
cp _plugins/vanna-sql/service/.env.example "$HOME/.pyflow/plugin_services/vanna-sql/.env"
```

不填数据库配置时使用 Vanna 内置 `MockLlmService` 固定回复（便于验证启动链路）；配置 `VANNA_DB_*` 后连接 MySQL，模型走 `OPENAI_*` 环境变量。页面与官方 `/api/vanna/v2/chat_sse` 对接，支持流式文本、代码块、表格与状态组件渲染。

## 启动

服务插件安装到 `$PYFLOW_HOME/plugin_services/vanna-sql`（默认 `~/.pyflow/plugin_services/vanna-sql`）。在 PyFlow 的「Vanna问SQL」页面点「启动服务」即可；也可手动运行 `bash _plugins/vanna-sql/service/run.sh`。
