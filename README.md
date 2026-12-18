# AutoTest · 智能汽车软件自动化测试管理平台

面向汽车软件测试场景的可运行个人工程项目，集成测试用例管理、任务调度、虚拟车辆实时监控、自动化执行、测试结果报告、缺陷跟踪。**仅用于软件仿真与教学：所有车辆、DBC 报文、设备和故障均为虚构模拟，不涉及任何真实汽车、ECU 或物理 CAN 总线。**

## 设计
- `frontend/`: Vue 3 + TypeScript 企业级管理界面，包含浅色管理区与深色车辆监控区。
- `backend/`: FastAPI REST / WebSocket 服务，持久化用例、任务、结果、缺陷；本地 SQLite 演示。
- `engine/`: Python/Pytest 可重复测试、模拟车辆及虚拟 CAN、确定性故障注入。
- `docs/contracts/`: 公共 API、执行引擎合同。
- `tests/`: 跨模块集成验收；`scripts/` 本地运行；`deploy/` 容器部署。

## 快速运行（开发环境）
在项目根目录运行。需要 Python 3.11+（建议 3.12）、Node.js 22+ npm。
Linux/macOS 与 Windows 启动命令见 [docs/quickstart.md](docs/quickstart.md)。容器运行见 [docs/deployment.md](docs/deployment.md)。
前端 http://localhost:5173，API http://localhost:8000/docs。

默认演示账户仅适合本地教学，请勿在公网使用：`admin / admin123`、`tester / tester123`、`developer / developer123`。发布前务必更改密钥及密码。

## 业务流
登录 → 用例筛选与管理 → 选择虚拟设备 → 创建/执行任务 → 监控车辆信号、任务进度及日志 → 查看报告、失败原因 → 创建并跟踪缺陷 → 清除故障复测与报告下载。

## 文档
- [总体架构](docs/architecture.md)
- [接口约定](docs/contracts/api-v1.md) · [引擎约定](docs/contracts/engine-v1.md)
- [演示验收路径](docs/demo.md) · [工程验证报告](docs/acceptance.md)
- [开源参考与依赖声明](docs/references.md)

以实际运行验收记录为准，不把设计中的可选功能写成已实现，不虚构企业客户、生产数据或真实车辆测试经历。
