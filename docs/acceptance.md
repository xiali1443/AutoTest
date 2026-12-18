# AutoTest v0.2 QA 修复验收

**2026-12-18 · 仅本地虚拟车辆软件仿真 · 原生四智能体协作**

由原 v0.1 验收报告驱动，按 A–G 及 Windows 测试清理、前端设备加载时序逐项返工。无实体车辆、ECU、物理 CAN 或生产系统。此前云端临时环境重置，已从 SHA-256 校验一致的 v0.1 源码及各模块变更恢复到用户授权的隔离 Windows 项目目录，不覆盖已有工程。

## 1. 实测结果

验证环境：Windows、Python 3.12.8、Node.js 24.20.0；Python 依赖安装在独立 .venv，pip check 无损坏依赖。使用临时 SQLite 数据库和 localhost 连接，未使用个人数据库。引擎及模块早期测试也在 Linux 云端通过，最终全量在 Windows 复跑。

| 项目 | 实际结果 |
|---|---|
| Windows 完整 Python 第1轮 | 105 passed, 1 warning in 35.93s；退出码 0 |
| Windows 完整 Python 第2轮 | 105 passed, 1 warning in 38.13s；退出码 0 |
| 引擎 | 71/71；Windows 独立运行 1.06s，正常注册用例 41/41 |
| 后端 | 19/19；包含 QA 证据、迁移及优先问题回归 |
| 契约 / E2E / 追加 QA | 15/15；实际 Uvicorn 进程停止、端口释放、重启、SQLite 历史结果持久化 |
| Windows 前端 | 7/7 Vitest；Vue 类型检查及生产构建通过；仅包体积提示 |
| 数据库 | v0.1→v0.2 Alembic 迁移 / 差异核对 / 降级重升的临时数据库验证通过；历史无可信身份不填造 |
| Windows 隔离 Chromium | 真实登录、注册目录、WebSocket 虚拟遥测/CAN、默认设备下发、报告，部分取消浏览器与 JSON 一致；退出码 0、无 JS pageerror |

上游 Starlette 测试客户端弃用 warning 不影响退出码。完整 Python 套件的复跑命令（PowerShell，从根目录）：

```powershell
$env:PYTHONPATH="$PWD\backend;$PWD"
$env:NO_PROXY="localhost,127.0.0.1"
.\.venv\Scripts\python.exe -B -m pytest -q engine/tests backend/tests tests --tb=short -p no:cacheprovider
```

Windows 测试清理改为私有 stop 文件通知实际 Uvicorn 子进程退出，父进程不保留日志句柄；等待进程和 loopback 端口释放，必要时只回收测试自身 PID/进程组。随后清理验证过的测试临时目录。两轮真实 Windows 测试均成功退出，原 WinError32 未复现。

## 2. 原验收问题 A–G

| 编号 | 修订及回归证据 |
|---|---|
| A 高 | 默认历史重试复用冻结断言；换绑蓝牙到音量不会改变原测试身份。显式新版重试另入口；不同 script_ref/revision 标不可比，fixed=0。清故障再执行原断言通过时可计修复。 |
| B 高 | 缺陷复测关联同业务用例及可信原失败断言身份、后续已完成可比结果。无关任务/换绑拒绝；人工判断须原因并独立记录操作者、时间、方式。 |
| C 高 | 到期 queued 先过滤并扫描可领取资源，100 条次日任务不会阻塞空闲设备即时任务。 |
| D 高 | 只计可比的明确 failed→passed / passed→failed 为修复 / 回归；取消、错误、未执行、未选择有独立分类。 |
| E 中 | 统一 JSON、HTML 与 UI 公式：有效断言通过率=passed/(passed+failed)，执行完成度=有记录/计划；4 项计划、1 通过1取消2未执行 → 100% / 50%。无有效断言返回 null、UI 为 —。 |
| F 中 | CSV/XLSX typed expected 往返，包括结构值、布尔、数字、null、纯字符串，保留表格公式防护。 |
| G | 幂等匹配原始请求指纹，默认故障值解析前查重；设备变化/离线后重放返回原任务，同 Key 不同请求拒绝。 |
| 设备加载 | 前端创建任务在设备列表未就绪时不能提前下发；默认设备选取后可手动调整。 |
| Windows 清理 | 两轮完整 105 passed、退出 0；重启保留持久化历史。 |

独立 QA 派生测试位于 tests/test_independent_qa_v02.py，后端扩充 tests，契约 tests/test_contract.py、E2E tests/test_e2e_api.py。精确定义见 [v0.2 契约](contracts/qa-v0.2.md)。

## 3. 真实浏览器验证

Chromium 使用独立临时 profile，关闭背景网络、代理仅绕过 loopback、Playwright 阻止非 loopback HTTP 请求；不使用用户已有登录浏览器 profile。执行实际 API + 虚拟引擎的正常任务与部分取消任务。首次实测发现同路由 report id 更新不刷新，补充 watcher、避免陈旧请求覆盖、按新 id 加载后重跑通过。最后输出：

PASS: partial cancellation browser/JSON metrics match, pass_rate=100%, completion_rate=50%, cancelled=1, not_run=2.

PASS: browser login, registered catalog, live WS telemetry + CAN, real run submission, report; no uncaught page errors.

另有实际 v0.2 监控页与取消报告截图；图中 CAN、电池、设备及车速均为虚拟软件数据，不是实体车辆。

## 4. 边界与待后续 v1.0 检查

v0.2 是 QA 问题修复候选，不是实际车载产品。Docker/MySQL/Redis/Celery 联合拓扑未运行，独立远程执行客户端、实车、生产级安全/高可用仍不属于本次验收。Windows 测试通过，但完整一键启动/部署流程将在下一轮独立 QA 检查。报告比较、复测候选及统计 UI 已补充，用户/项目/独立审计页面和大规模服务端分页等不在本次原高优四项之内。全部后续问题需由独立 QA 继续评估；不以“源码已修复”代替实测。
