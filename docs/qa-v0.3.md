# v0.3 本地 QA 修订记录

2026-12-18；从已推送 v0.2 标签继续，不修改既有版本历史。用户授权的独立 Windows AutoTest 工程中操作，全部使用 localhost、临时 SQLite 与虚拟车辆模拟器。

## Windows 启动（独立 QA P1）

原版在 PATH 指向损坏的 Anaconda 时，干净解压后执行 `pwsh -NoProfile -File scripts/bootstrap.ps1` 失败。v0.3 的 Bootstrap 实际探测 Python 3.11+、venv、ensurepip，不盲目信任第一个 PATH 命令；支持 `-PythonExe` 显式路径，兼容常见官方安装目录；不会修改系统 PATH、不会覆盖失效的已有虚拟环境。也在安装前检查 Node 22+ 和 npm。

监督启动器 `run-local.ps1` 只启动本机 API/Vite，API 子进程通过私有停止文件协作退出，监督器等待所拥有的子进程和端口释放，不会按端口杀死其他进程。支持 `-ApiPort`、`-WebPort`、`-SmokeTest`；烟雾模式使用隔离临时 DB，实际通过 Vite 代理登录并读取真实注册目录。

### 实际 Windows 检查（安装于测试专用干净副本）

| 项目 | 实测 |
|---|---|
| 干净 v0.2 源码叠加新启动脚本，无 .venv 或 node_modules | SHA-256 校验的源 ZIP，新目录解压 |
| 原 QA 命令 `pwsh -NoProfile -File scripts/bootstrap.ps1` | 正确跳过损坏 Anaconda、选择官方 Python 3.12.8；pip 安装、pip check 无损坏依赖，npm ci 148 包，退出码 0 |
| 主工程 `run-local.ps1 -SmokeTest -ApiPort 18000 -WebPort 15173` | 真实 API/Vite/代理、41 个注册业务用例，端口释放，退出 0 |
| 干净副本 `run-local.ps1 -SmokeTest -ApiPort 18002 -WebPort 15175` | 同上；未创建普通 demo DB，退出 0 |
| 干净副本正常交互启动（非 SmokeTest、指定临时 SQLite） | Vite/API 18004/15177 实际启动并等待 Enter；输入 Enter 后两服务退出、端口释放，退出 0 |
| 错误显式 `-PythonExe` | 给出清晰提示、退出码 1，既有独立 venv 保留 |
| 启动器单元测试 | 2/2，通过；占用端口拒绝且不会停止他人监听；拒绝清理非本次启动临时目录 |

无需生产硬件或服务；上述验证不等价于 Docker/MySQL/Redis/Celery 整体部署。其余 v0.3 独立 QA 发现及完整验收结果在改动集成后补充。
## v0.3 全量验收（合并后 Windows）

| 项目 | 实测 |
|---|---|
| 完整 Python 第1轮 | 122 passed, 1 warning in 45.05s；退出码 0 |
| 完整 Python 第2轮 | 122 passed, 1 warning in 42.96s；退出码 0 |
| 引擎 | 75/75；独立 4 项并发测试验证两个虚拟设备真实重叠执行、CAN/fault/cancel/资源释放隔离 |
| 后端 | 24/24；最新全量可比证据、冲突/省略较新失败均拒绝，独立设备并行、停止回收、非有限 JSON 防护 |
| 契约、E2E、独立 QA、启动器 | 23/23；含 6 项 v0.3 独立证据/并发/非法值、2 项端口及清理作用域 |
| 前端 | 24/24 Vitest；Vue 类型检查及 Vite 构建 exit 0；仅包体积提示 |
| 合并后启动 smoke | API 18006/Vite 15179，真实用例目录 41、同源代理，双方退出和端口释放，退出 0 |
| Windows 实际 headless Chromium | localhost only，登录、注册目录、实时 WS/CAN、真实任务、报告、部分取消统计一致（100%有效断言/50%完成度、取消1/未执行2），无未捕获页面错误 |

使用原生 Windows Python 3.12.8、Node.js 24.20.0，项目独立 venv，数据库仅用测试临时 SQLite。Starlette 上游弃用警告不影响通过。前端脚本版本 0.3.0，API 0.3.0。两轮命令：

```powershell
$env:PYTHONPATH="$PWD\backend;$PWD"
$env:NO_PROXY="localhost,127.0.0.1"
.\.venv\Scripts\python.exe -B -m pytest -q engine/tests backend/tests tests --tb=short -p no:cacheprovider
```

## 独立 QA 五项 v0.2 发现在本候选版本修订

1. 业务用例编辑备注等字段，不再把原有 expected JSON 类型转为字符串。显式编辑模式区分纯文本、结构化 JSON；测试含 null、布尔、数字、对象、数组及文本。
2. 自动缺陷解决必须选择新于原失败、同同一断言身份且全部已知可比复测中最新可用通过证据；较新失败即使没有被选也不可忽略。相同时刻冲突保守拒绝。历史证据与人工解决仍明确分开记录。
3. Windows clean bootstrap 与正常启动/Enter 停止已经实际验证，详见前述表。
4. 本地默认 4 个并行工作槽（AUTOTEST_LOCAL_WORKERS 1..16）；同一虚拟设备串行，空闲设备在可用槽时可立即执行。真实并发、单设备资源互斥、取消与停止/重启回收通过测试。
5. 非有限 JSON NaN / Infinity / 嵌套值通过 create、PATCH 及导入收到输入错误，不污染数据库（普通 null 保留）。前端编辑亦拒绝非有限值。

本次是 v0.3 里程碑，等独立 QA 对冻结版再验后才决定 v1.0。真实汽车/生产安全/分布式 MySQL、Redis、Celery、Docker 运行均不作已验证声明。本次未运行生产部署；Windows 关闭后后续工作可使用完整源 ZIP 在云端继续，Windows 专项验证记录在此保留。
