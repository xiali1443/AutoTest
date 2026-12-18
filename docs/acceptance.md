# AutoTest v0.1 实际验收记录

**2026-12-18 · 本地软件仿真环境**

项目从基础目录开始实现，未连接实体车辆、ECU 或物理 CAN，未使用企业生产数据。这里的“真实执行”特指代码中已注册的虚拟车辆断言实际运行，而非前端随机动画或后端固定 JSON；不表示真实汽车测试。

## 1. 验证环境与命令

- Python 3.12.16、Node.js 24.24.0、npm 11.21.3。
- 在隔离虚拟环境安装 backend/requirements-dev.txt 和 engine/requirements-dev.txt；`pip check` 无损坏依赖（SQLite 演示测试）。
- 从根目录执行：

```bash
PYTHONPATH=backend:. .venv/bin/python -m pytest -q engine/tests backend/tests tests
```

最终实际输出：

```text
........................................................................ [ 93%]
.....                                                                    [100%]
77 passed, 1 warning in 12.87s
```

警告为 FastAPI/Starlette 上游测试客户端弃用说明，未影响通过结果。

| 测试 | 结果 | 具体验收 |
|---|---:|---|
| 引擎 Pytest | 62/62 | 41 条注册断言、7 类故障、正常及异常响应区别、重复性、DBC/虚拟帧、线程取消、超时、导出 |
| 后端 Pytest | 11/11 | 登录/JWT/RBAC/项目隔离、输入验证、实际引擎、数据库任务、取消/回收、设备互斥、导入导出、WS、用例版本、对比 |
| 组合契约 + E2E | 4/4 | 三个引擎/JSON 契约测试；一个通过实际 Uvicorn HTTP、WebSocket、真实引擎和临时 SQLite 的业务流程 |
| Alembic | 通过 | 临时空 SQLite 库 upgrade/current/check/downgrade/re-upgrade；无迁移差异 |
| Shell/Compose | 语法核验通过 | Bash 脚本语法、两份 Compose YAML 解析通过；Docker CLI 不在验证环境内 |

## 2. 组合 E2E：真实引擎故障闭环

`tests/test_e2e_api.py` 自动启动独立 Uvicorn 临时端口和一次性 SQLite 数据库：
1. 未登录被拒绝；用本地演示用户登录，读取实际 41 条引擎注册用例及虚拟设备。
2. 新建业务用例，关联 CAB-BT-001；未注册 script_ref 返回错误，不执行任意代码。
3. 无虚拟故障执行正常测试，passed。
4. 注入 bluetooth_timeout，实际断言预期 true、实际 false，failed。
5. 关联该任务/用例创建缺陷，读取失败结果与日志。
6. 清空故障、重试任务，passed；记录复测、更新缺陷为 resolved。
7. 下载 HTML 与 JSON 结果，读取实际虚拟遥测历史；三次任务测得通过率 66.67%。
8. WebSocket 收到运行进度和遥测事件。
9. 关闭并重新启动 API，使用同一临时数据库，核对历史通过/失败任务与已解决缺陷仍存在。

## 3. 模块能力与边界
- 前端：工作台、用例、任务、实时车况/虚拟 CAN、报告、缺陷、设备与设置，真实 API 与明确标注的独立 Mock 模式。
- 后端：SQLite + SQLAlchemy、JWT、角色与项目访问控制、持久化队列、定时任务、设备条件占用、取消、重试、幂等、实时事件、报告、用例 Excel/CSV 导入导出、缺陷与相关运行、审计、Alembic。
- 引擎：可重复的虚拟车辆状态模型，教学 DBC 与本地 virtual CAN，41 条有独立真实预期值和实际值的测试，7 类故障、日志、CLI、JSON 与 Allure 兼容结果。
- Docker Compose：本地 SQLite 默认拓扑，以及可选 MySQL/Redis/Celery 开发演示拓扑。当前未实际运行 Docker/MySQL/Redis/Celery 服务，不声称分布式部署验收通过。

尚未完成/未验证：公网生产安全、真实硬件、复杂自定义故障配置 UI、独立远程执行客户端、生产级并发/故障恢复/高可用、自动化真实车辆认证。项目层版本列表和两次运行对比，不等价于完整软件版本实体/版本快照体系。Windows 启动脚本已编写但未在 Windows 上验证。参阅模块详细验证文件，前端验证见下方。

## 4. 前端实际验证

- `cd frontend && npm run build`：Vue 类型检查以及 Vite 生产构建通过；体积优化提示不影响构建。
- `npm test`：2/2 Vitest 测试通过（独立 Mock 确定性流程以及状态/格式工具），不将其计入真实引擎测试。
- 浏览器验证：独立 Mock 登录后 8 个业务导航页正常渲染；通过浏览器创建任务、查看实际 Mock 执行结果及报告、应用与清除模拟过热故障、历史回放，无未捕获页面错误。Mock 明确标注，不计入真实测试引擎结果。
- 集成负责人使用独立 Chromium 与一次性 SQLite DB，实际启动 Uvicorn + Vite，确认真实 API 登录、引擎注册用例列表、车辆监控页面、实际 WebSocket 信号、动态趋势与虚拟 CAN 数据正确呈现，并在界面创建正常测试任务、等待实际引擎完成、打开报告显示实际结果；无未捕获页面错误。实际输出：`PASS: browser login, registered catalog, live WS telemetry + CAN, real run submission, report; no uncaught page errors.` 使用 `tests/browser_smoke.py`，需要另行安装 Python Playwright 与可用 Chromium；默认业务启动不依赖浏览器测试包。监控截图通过浏览器实际采集，不是人工拼图或独立 Mock。
- 未完成：完整项目/用户 CRUD UI、独立审计页面、大规模服务端分页（前端最多读取 100 项再本地筛选）、逐用例回归对比 UI。相关接口能力与界面能力以模块文档区分。
