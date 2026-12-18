# AutoTest v1.0 · 智能汽车软件自动化测试管理平台

面向汽车软件测试场景的可运行个人工程项目，集成测试用例管理、任务调度、虚拟车辆实时监控、自动化执行、测试结果报告、缺陷跟踪。**仅用于软件仿真与教学：所有车辆、DBC 报文、设备和故障均为虚构模拟，不涉及任何真实汽车、ECU 或物理 CAN 总线。**

## v1.0 本地软件仿真验证

本版本从 v0.4 冻结代码晋升，仅调整版本标识与交付文档，不新增业务行为。验收范围、门槛和实测证据见 [v1.0 验收报告](docs/release-v1.0.md) 与 [验收标准](docs/release-criteria.md)。本项目只用于虚拟车辆教学与个人作品演示，不属于真实汽车生产或安全认证软件。

## v0.4 监控设备隔离修订

独立 QA 发现设备切换期间迟到历史响应导致错车回放。修订将异步读取、回放、故障操作与 WebSocket 绑定设备代次并拒绝跨设备遥测；A→B、A→B→A 延迟响应已经过真实 loopback 浏览器回归。详见 [v0.4 验收记录](docs/qa-v0.4.md)。独立冻结版本复验通过后才决定本地 v1.0，门槛见 [v1.0 验收标准](docs/release-criteria.md)。

## v0.3 QA 修订

修复最新复测依据冲突、不同设备本地并行、非有限 JSON 校验、预期值类型编辑及 Windows 干净启动。当前独立 QA 再次复验前为候选里程碑；详见 [v0.3 验收记录](docs/qa-v0.3.md)。

## v0.2 QA 修订
历史执行快照、复测证据、报告分类/统一统计、调度、typed CSV/XLSX 和原请求幂等已按 v0.1 反馈修订。Windows 完整测试套件两轮均 105 passed，前端 7 项测试及构建通过，真实 localhost 浏览器任务和取消报告复验通过。详见 [验证报告](docs/acceptance.md) 及 [修订契约](docs/contracts/qa-v0.2.md)；本地 v1.0 独立 QA 仍待后续。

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
- [演示验收路径](docs/demo.md) · [v1.0 交付验收](docs/release-v1.0.md) · [v0.2 历史验收](docs/acceptance.md)
- [开源参考与依赖声明](docs/references.md)

以实际运行验收记录为准，不把设计中的可选功能写成已实现，不虚构企业客户、生产数据或真实车辆测试经历。
