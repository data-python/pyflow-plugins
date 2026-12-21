# ZeroRunner 外部服务插件

- 本目录与前端页面同属 `_plugins/zerorunner/`。`service.json` 是 **external** 模板：
  不提供安装包，也不由 PyFlow 拉起进程，只给出默认地址与探活模板。
- 插件页填写的地址由 `service.configure` 规范化后保存到
  `$PYFLOW_HOME/plugin_services/zerorunner/service.json`；探活请求该地址的 `/`，
  HTTP 2xx/3xx 视为已连接。
- 上游：[baizunxian/zerorunner](https://github.com/baizunxian/zerorunner) 2.1.5，
  根 LICENSE Apache-2.0，前端 MIT（vue-next-admin 派生）。上游代码与运行时都不进本仓库。

## 需要自己准备的服务

上游默认部署是 5 个常驻进程：FastAPI（`backend/`，`start.sh` 默认 `8998`，`main.py` 开发端口 `9101`）、
Celery worker、Celery beat、MySQL（5.7/8.0）、Redis（6）。插件嵌入的是前端页面，因此填写的地址应是
**托管了前端 dist 的地址**（nginx 或任意静态服务），并把 `/api` 反代到后端；例如 nginx 监听 `8998`，
`/` 指向 `frontend/dist`，`/api` 反代到后端的 `8000`。

1. 准备 MySQL 与 Redis：上游仓库带 `docker-compose-db-redis.yml`（MySQL 5.7.43 + Redis 6.2.5），
   也可以本机自装（实测 Ubuntu 22.04 的 MariaDB 10.6 + Redis 6.0 可直接导入运行）；新建 `zerorunner`
   库并导入 `backend/db_script/zerorunner.sql`（40 张表）。
2. 配置后端：复制 `backend/.env.example` 为 `backend/.env`，按实际地址改
   `MYSQL_DATABASE_URI`、`REDIS_URI`、`CELERY_BROKER_URL`、`CELERY_RESULT_BACKEND`、
   `CELERY_BEAT_DB_URL`（MySQL 8 若报 `only_full_group_by`，按上游 README 改 `sql_mode`）。
   依赖按上游 `backend/pyproject.toml`（`requires-python >= 3.12`）安装；Python 3.12 + pip 实测还要补：
   - `pip install "setuptools<81" packaging`（gunicorn 20.1.0 需要 `pkg_resources`，kombu 需要 `packaging`）；
   - `pip install "kombu==5.3.7"`：新版 kombu 要求 `redis-py >= 6.1`，与上游钉的 `redis==4.5.1` 冲突，
     不钉钉时 worker 启动会报 `VersionMismatch`。
3. 启动后端三个进程（在 `backend/` 目录下）：
   - API：`gunicorn main:app --workers 2 --worker-class uvicorn.workers.UvicornWorker --bind 127.0.0.1:9101`
     （等价于 Linux 的 `sh start.sh app 9101`）。实测直接 `uvicorn main:app` 会在导入阶段报
     `SystemError: There is already a running event loop in this thread!`（`celery_worker.worker.AsyncIOPool()`
     拒绝已有事件循环的线程）；`python main.py` 的 reload 模式可正常起在 `127.0.0.1:9101`。
   - Celery worker：`celery -A celery_worker.worker.celery worker --pool=gevent -c 4 -l INFO`
     （实测可用；Windows 按上游 README 用 solo 池）。
   - Celery beat：`celery -A celery_worker.worker.celery beat -S celery_worker.scheduler.schedulers:DatabaseScheduler -l INFO`。
     启动时会对内置 `celery.backend_cleanup` 报 `'zoneinfo.ZoneInfo' object has no attribute 'zone'`
     （celery 5.4 用 zoneinfo，上游自定义调度器按 pytz 取 `.zone`），实测 beat 进程仍存活并持续 sync，
     该内置清理项被跳过；库内自定义定时任务未逐一验证。
4. 构建并托管前端：在 `frontend/` 下 `npm install --legacy-peer-deps`（monaco-editor 与
   vite-plugin-monaco-editor 的 peer 声明冲突，不加装不上），再 `npm run build`。构建前把
   `.env.production` 的 `VITE_API_BASE_URL` 改成本机后端地址（如 `http://127.0.0.1:9101`，不要带 `/api`，
   前端会自动拼 `VITE_API_PREFIX`），`VITE_WBE_SOCKET_URL` 改为 `127.0.0.1:9101`。产物 `dist/`
   交给 nginx 或任意静态服务（hash 路由，不需要 history 回退）；因后端 CORS 为 `*`，实测
   `python3 -m http.server 8998 --bind 127.0.0.1 --directory frontend/dist` 挂在 8998 即可直连 9101，
   不必配 nginx 反代。
5. 打开本插件页，填写地址（如 `http://127.0.0.1:8998/`）后点「保存并连接」；探活通过后自动
   iframe 嵌入，可点「新窗口打开」。

## 注意

- 只绑定 `127.0.0.1`，不要暴露公网；上游种子数据自带弱口令 `admin/123456`、`xiaobai/123456`，
  首次启动后立即修改；CORS 为 `*`；自定义函数是存库 Python 源码后 `exec`（平台固有功能，
  等于任意代码执行）。
- UI 自动化开箱不工作：`autotest/services/ui/ui_case.py` 与 `autotest/apis/websocket/ui/web_ui_case.py`
  硬编码了作者自己的 Selenium 地址（`xiaobaicodes.com:4444/wd/hub`），要么改上游代码，要么另起
  Selenium Grid 并改地址；接口自动化不受影响。
- 以上步骤已在 Linux VM 实跑验证（2026-12-21，上游 commit `fe48cb3`，MariaDB 10.6 + Redis 6.0 +
  Python 3.12）：种子 SQL 导入成功，`admin/123456` 登录与鉴权接口正常，Celery worker 可执行任务
  （上游 `config.py` 注释了 `result_backend`，`.get()` 取不到结果属上游行为）；PyFlow 插件页
  「保存并连接」→ 探活通过 → iframe 嵌入 ZeroRunner 登录页并登录进入首页正常。首页仪表盘 ECharts
  区域在 headless Chromium 下抛过 `getAttribute` 报错（来自上游 echarts 产物，图表区空白，不影响登录与导航）。