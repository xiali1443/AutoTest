# AutoTest 后端开发说明

## 运行

Python 3.12，FastAPI + SQLAlchemy 2.0 + Pydantic + JWT。默认 SQLite 持久化数据库，不依赖 Redis/MySQL，任务由单进程内有界工作线程池异步执行。车辆、DBC、故障均为虚拟教学数据；真实模式指调用实际本仓库仿真引擎，而非真实车辆。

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
- 本地有界工作线程池保证单进程队列的行为；不要在 QUEUE_MODE=local 下启动多个 Uvicorn worker。API 重启后 queued 保留；既有 running 转 error、锁释放，允许重试。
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

## v0.2 QA 返工：执行证据与数据完整性

- 新任务将业务用例版本、注册脚本、引擎独立断言的 revision/expected 写入不可变执行快照；结果记录同一身份。执行前和执行器结果均验证绑定，不允许把元数据里的 expected 当实际断言。
- `POST /runs/{id}/retry` 固定原运行快照、采用当前设备故障；已不可用的原断言版本返回 409。显式 `POST /runs/{id}/retry-latest` 才读取最新用例版本。对比只在同业务用例且注册脚本、断言 revision 彼此一致的结果上统计 failed→passed 为 fixed、passed→failed 为 regression。取消、错误、未执行、新增、移除、不可比单列；故障列表不同记录条件变化，不阻止相同断言的复测。
- 缺陷复测候选必须关联原失败断言的业务用例及断言版本，并为其之后完成的有效断言；无关运行、旧版缺失指纹、错误/取消均不能冒充有效复测。有效失败复测可登记但不能单独证明解决。人工解决必须记录理由、操作者和时间；审计中保留方法与关联证据，重新打开不删除审计。
- 调度先按条件过滤到期且设备可用的任务（排除其他用户有效预约），再按创建时间与 ID 排序及 LIMIT。锁竞争仍使用原子条件更新。
- 报告 canonical 口径：planned=计划，executed=已记录结果（包含取消及错误），asserted=passed+failed，pass_rate=passed/asserted，缺少有效断言时 null；completion_rate=executed/planned，not_run=planned-executed。API JSON 顶层与 summary 同口径，HTML/CSV/XLSX 同步。报告中分列取消、错误及未执行。
- 用例导出新增 `autotest_encoding=json-v2`，expected/steps 使用 JSON 单元格编码（保持 null/布尔/数字/列表/字典/普通字符串），对公式前缀及原生单引号采用可逆转义。无编码标记的旧导入继续支持，但不猜测 expected 的字符串类型。请勿修改编码标记后重新导入。
- Idempotency-Key 根据请求原始语义指纹（faults 省略/null 表示继承，显式空数组表示无故障）判重；重放在读取当前设备状态前返回原任务。旧版未保存指纹，无法验证的历史幂等键返回 409。
- Alembic revision `8af02c11b202` 迁移新增证据字段，旧历史不补造 revision 指纹；旧已解决/关闭缺陷标记 legacy_unverified。应用启动自动执行到 head；对表/列集合完全匹配 v0.1、无迁移版本表的快速演示库自动 stamp v0.1 再升级。未知未版本化库拒绝启动，先备份并检查。遗留 queued 快照没有 revision 时不会执行未验证断言，而变为 error；遗留历史原快照重试要求显式最新版本入口。

本版本仅适用于本地虚拟测试；数据库迁移与 QA 验收结果以实际运行报告为准。请勿将模拟结果用于车载安全认证；MySQL/Celery/Redis 联合部署仍需独立验证。

## v0.3 QA 返工：最新证据、虚拟设备并发与 JSON 完整性

- 缺陷证据按关联用例断言完成时刻（`finished_at`）排序，不按用户选中顺序或新建任务时刻排序。只有全部最新、可比、已完成的证据同为通过，且选择包含至少一项最新通过时，才允许复测解决。旧通过与新失败同时选中或仅选择旧通过均拒绝；同完成时刻存在冲突也拒绝。候选接口返回 `latest`、`eligible_for_resolution`、`superseded_by`、`finished_at`，历史候选仍保留。人工解决须显式 `resolution_method=manual` 并填写理由，不能冒充复测通过。
- 本地调度单进程改为有界线程池，默认 4 个并发执行器，可用 `AUTOTEST_LOCAL_WORKERS=1..16` 配置。每个不同设备使用独占数据库资源锁、独立仿真实例；同一设备仍按到期/到达顺序互斥。关闭时取消所有活动任务并等待已提交线程退出；不让本地过期回收与活跃工作线程争抢相同设备锁。重启保留 queued，恢复未结束任务及锁；SQLite WAL 持久化。Celery/MySQL/Redis 分布式模式仍需独立实测。
- API 及导入拒绝非有限 JSON 数值（NaN、Infinity、-Infinity 或溢出指数），包含嵌套值。返回 422，不回显不可序列化的原始输入；不会落库。合法 JSON null 和普通文本 "NaN" 仍保留原类型。
