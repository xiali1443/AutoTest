# AutoTest 后端开发说明

## 运行

Python 3.12，FastAPI + SQLAlchemy 2.0 + Pydantic + JWT。默认 SQLite 持久化数据库，不依赖 Redis/MySQL，任务由单个进程内的工作线程异步执行。车辆、DBC、故障均为虚拟教学数据；真实模式指调用实际本仓库仿真引擎，而非真实车辆。

在仓库根目录执行：

```bash
python -m venv .venv
# Linux / macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt -r engine/requirements.txt
# Linux / macOS
export PYTHONPATH=backend:.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log --log-level warning
```

Windows PowerShell 用 `$env:PYTHONPATH="backend;."`，其它命令一致。Swagger 是 http://localhost:8000/docs；健康检查 http://localhost:8000/api/v1/health。默认 demo 模式启动自动、幂等地初始化项目、用户和引擎注册用例；保留已有修改、软删除和运行记录。后台数据库默认 `backend/data/autotest.db`，可由 `DATABASE_URL` 指定。请勿把演示密码用于网络部署。

| 演示用户 | 密码 | 访问权限 |
| --- | --- | --- |
| admin | admin123 | 全部项目、管理用户/设备、审计 |
| tester | tester123 | 所属项目，维护用例、任务、缺陷、故障 |
| developer | developer123 | 所属项目，读取测试数据、处理缺陷 |

`ENGINE_MODE=real`（默认）调用 engine 的已注册 Python API；`ENGINE_MODE=mock` 是仅用于后端单独开发的两条 mock 测试，遥测和健康检查标注 adapter=mock，不可将其当作引擎验收结果。测试只允许已注册 script_ref；上传的 CSV/XLSX 是业务用例元数据，不能修改引擎断言或执行脚本。

## 数据库与迁移

初始 Alembic revision `68d40025e07b` 显式定义表和索引；支持 SQLite 与 MySQL 方言。新环境先执行：

```bash
python -m alembic -c backend/alembic.ini upgrade head
python -m alembic -c backend/alembic.ini current
python -m alembic -c backend/alembic.ini check
```

如使用默认 SQLite 快速演示，应用启动也能通过 SQLAlchemy create_all 创建初始表。已有由 create_all 建立的完全一致初始数据库可先备份、检查 schema，再 `alembic -c backend/alembic.ini stamp 68d40025e07b`；不能直接对不同结构 stamp。正式环境先执行迁移，后启动 API。不要对有业务数据的数据库执行 downgrade base。

MySQL 8：设置 `DATABASE_URL=mysql+pymysql://USER:PASSWORD@HOST:3306/autotest?charset=utf8mb4`，使用专用低权限账号，连接细节注入环境变量。PyMySQL[rsa] 支持默认 caching_sha2_password。演示默认 JWT 密钥只能用于本地；正式环境 `AUTOTEST_DEMO=0`、强随机 `JWT_SECRET`（至少 32 字符），并用 `python -m app.cli create-admin --username admin` 交互创建初始管理员。API 可配置 CORS_ORIGINS（逗号分隔）。

## 任务与引擎联调

- POST /api/v1/runs 将任务及用例元数据快照、故障配置写入数据库。
- 数据库条件更新原子占用每辆设备并将 queued 改为 running；同一设备不能同时处理多个测试任务。可通过 scheduled_at 指定 UTC 执行时刻、timeout_s 限制任务时长、Idempotency-Key 防止重复创建。
- 独立 TestEngine 执行注册 ID，不执行 Python/Shell 字符串。按业务 Case.id 关联结果，预期/实际取自真实引擎断言而非业务元数据。每条结果、日志及进度持久化，取消通过协作式 cancel()；正常、失败、取消、error 终态释放设备锁。
- 独立监控引擎约每秒推进虚拟时间并持久化遥测，不扰动正在执行的断言；任务期保存实际执行引擎的样本。
- 一个本地工作线程保证单进程队列的行为；不要在 QUEUE_MODE=local 下启动多个 Uvicorn worker。API 重启后 queued 保留；既有 running 转 error、锁释放，允许重试。
- 可选 QUEUE_MODE=celery：Redis broker + Celery worker / beat，数据库仍是真实状态源，设备条件更新负责资源锁。Celery beat 每秒检查到期任务，超过 timeout_s + 30s 的失联任务被标为 error、释放设备。WS 轮询数据库，因此可以读取跨 worker 的结果。使用以下命令分别启动 worker 与 beat：

```bash
python -m celery -A app.workers.celery_worker:celery worker --concurrency=2 --loglevel=INFO
python -m celery -A app.workers.celery_worker:celery beat --loglevel=INFO
```

它们与 API 使用相同 DATABASE_URL、ENGINE_MODE、CELERY_BROKER_URL。推荐分布式模式使用 MySQL，不依赖本地 SQLite 文件共享。当前环境无 Redis/MySQL 服务，也没有 Docker CLI，因此此拓扑仅具备代码与部署配置，尚未执行容器/分布式端到端测试。

## API 快速演示

```bash
curl -s http://localhost:8000/api/v1/auth/login -H 'Content-Type: application/json' -d '{"username":"admin","password":"admin123"}'
# 从响应复制 access_token，以下以 TOKEN 为例
curl -s http://localhost:8000/api/v1/cases -H "Authorization: Bearer TOKEN"
curl -s http://localhost:8000/api/v1/runs -H "Authorization: Bearer TOKEN" -H 'Content-Type: application/json' -d '{"name":"蓝牙异常","device_id":"virtual-01","case_ids":["CAB-BT-001"],"faults":["bluetooth_timeout"]}'
# GET /runs/{id}、/results、/logs、/report?format=json 查询实际结果
# 清空 /faults 的 faults 数组后 /runs/{id}/retry 重新验证（重试沿用当前设备故障列表）
```

WS: `ws://localhost:8000/api/v1/ws?token=TOKEN&run_id=...`；断线重连时读取 REST 最新状态。WebSocket 使用 query token；Uvicorn 仅关闭 access log 时，INFO 级 WebSocket 握手日志仍可能记录完整查询串，因此启动必须同时使用 `--no-access-log --log-level warning`。部署反向代理、负载均衡和 APM 时也应关闭或脱敏 URL 查询串；不要把真实 token 写入日志或公开文档。仅通过 HTTPS/WSS 向远端提供服务。REST / WS 均检查身份及所属项目。

详见 [公共接口契约](../contracts/api-v1.md)、[引擎契约](../contracts/engine-v1.md)、[数据库关系](database.md)。

补充 API：
- GET/POST /users（管理员），POST/PATCH /projects（管理员，模块/版本/成员）。
- GET /engine/cases；GET /cases/{id}/versions；GET /cases/export?format=xlsx|csv；POST /cases/import（multipart file，限制 2 MB / 500 条）。
- POST /devices（仅虚拟设备），GET/POST /devices/{id}/reservations（高层时间预约校验）。
- GET /reports/compare?left_run_id=...&right_run_id=... 对比两次执行，输出修复/回归/新增/移除/变化标记。
- GET /audit（管理员）；GET /faults；GET /telemetry/history。

## 验证结果和已知限制

2026-12-18 实际测试：
- 安装了 SQLAlchemy 2.0.59、Alembic 1.20.1、PyMySQL 1.2.4、python-can 4.6.1、cantools 46.0.0。
- `PYTHONPATH=backend:. backend/.venv/bin/pytest -q backend/tests`：11 tests passed（真实 engine，不使用 mock）；覆盖认证与角色授权、项目隔离、注册 ID/版本、幂等、真实故障及复测、报告文件、缺陷、定时取消与重启、导入导出、WS、设备互斥和取消、超时、管理员用户创建和成员隔离、运行回归对比、非法导入。
- SQLite Alembic upgrade / current / check / downgrade base / re-upgrade 在独立临时空库通过，无新增迁移差异。
- 真实引擎独立 API smoke：注册 41 条，CAB-BT-001 正常通过，bluetooth_timeout 故障断言失败，期望 true 实际 false，仪表板据此实算通过率 50%。
- mock API smoke 独立通过，mock 不计入真实引擎结果。
- 测试输出存在 FastAPI/Starlette 与 pytest/anyio 上游弃用警告，不影响成功结果。

尚未完成/未验证：生产级身份安全（限流、MFA、刷新/吊销令牌、审计防篡改）、独立执行客户端、分布式 MySQL/Redis/Celery 运行实测、数据库备份/高可用、设备预约并发排他、软件版本实体与运行版本快照（当前项目有版本列表、可对比两次实际运行）、自定义复杂故障参数 UI、真实硬件。这个作品不应公开部署演示凭据或被当成汽车安全认证工具。
