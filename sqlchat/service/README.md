# SQLChat 服务插件（预置）

- 上游：[sqlchat/sqlchat](https://github.com/sqlchat/sqlchat)，MIT（以仓库 LICENSE 为准，版权所有 Bytebase；2025-01-09 已由 BSL 改为 MIT）
- 形态：独立本地服务，监听 `127.0.0.1:3001`；pyflow 只保存 `service.json` 清单并负责启停，不包含 SQLChat 源码
- 默认 `nodb` 模式，不依赖外部 Postgres；模型配置写在 `app/.env.nodb` 的 `OPENAI_API_KEY` 与 `OPENAI_API_ENDPOINT`

## 安装

```bash
bash _plugins/sqlchat/service/install.sh
```

已克隆上游时可复用：`SQLCHAT_SRC=/path/to/sqlchat bash _plugins/sqlchat/service/install.sh`。

## 启动

在 PyFlow 的「SQLChat」页面点「启动服务」即可；也可手动运行 `bash _plugins/sqlchat/service/run.sh`。
