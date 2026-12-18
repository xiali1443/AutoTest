# 自动化测试引擎（Engine）

> **完全虚拟的教学环境。** 所有车辆、ECU、信号、DBC 报文 ID 都是原创虚构示例，不连接真实汽车、诊断设备、物理 CAN 总线，不代表任何真实汽车协议或安全认证结果。

## 1. 快速运行

在项目根目录执行（Python 3.12）：

```bash
python -m pip install -r engine/requirements.txt
python -m engine list
python -m engine faults
python -m engine telemetry --ticks 5
python -m engine run --all --output reports/baseline.json
python -m engine run CAB-BT-001 CAB-BT-004 --fault bluetooth_timeout --output reports/fault.json
python -m engine run CAB-BT-001 --output reports/recovered.json
```

正常全量回归为通过（退出码 0）；第二次注入故障后，第一个用例应失败、第二个故障检测用例应通过，进程退出码 1 正是验证成功复现故障，**不是随机造失败**。CLI 允许预注册 ID 及七种虚拟故障；未知 ID、非法故障配置或无效参数退出码 2。没有任意脚本、通道名或设备路径输入。

### Pytest 与 Allure

```bash
python -m pip install -r engine/requirements-dev.txt
python -m pytest engine/tests -q
python -m pytest engine/tests --alluredir reports/pytest-allure
python -m engine run CAB-BT-001 CAB-BT-004 --fault bluetooth_timeout --alluredir reports/engine-allure
```

Pytest 收集每个独立场景参数化测试、生命周期测试及边界测试。CLI 的 Allure 导出生成 Allure 2 结果 JSON 与期望/实际/日志附件，可交给单独安装的 Allure CLI 展示；没有在这里捆绑或验证 Allure HTML 生成器。结构化 JSON 是后端报告的数据源。

## 2. 实现设计

```mermaid
flowchart LR
  A[预注册用例与独立预期] --> B[TestEngine 任务运行器]
  B --> C[VirtualVehicle 独立实例]
  C --> D["cantools 编码（虚构 DBC）"]
  D --> E["python-can VirtualBus TX"]
  E --> F["同进程同 UUID 通道 RX"]
  F --> G["cantools 解码"]
  G --> H[实际观测与断言比较]
  H --> I[用例结果 JSON / 事件 / Allure]
  C --> J[连续信号与有界历史]
```

每个实例采用固定随机种子（默认 42），随机数只用于电压信号的轻微抖动；**从不决定通过或失败**。虚拟时钟从固定教学时间点 2026-01-01T00:00:00Z 开始，每次 `tick()` 恰好推进一秒。真实开始/结束时间及耗时取运行时 UTC/单调时钟，不是模拟时钟。速度按加速、巡航、减速周期变化，SOC 随时间下降；温度、电流和转速依状态变化。

用例串行运行，每个用例使用全新模拟器 + 本次任务启动时复制的故障配置，保证用例之间无状态污染；监控实例独立持有状态和历史。若业务层每个设备创建一个长期监控实例，同时每个执行任务创建一个短期实例，则可并行管理多个虚拟设备。引擎保留当前/最近一次执行摘要，持久化和历史任务管理由后端完成。

虚拟 CAN 使用 **python-can 的 virtual 接口**，明确指定 `ignore_config=True`，不会从本机 CAN 配置读取真实硬件接口。发送与接收分别创建两个 VirtualBus，通道为每个实例生成的随机 UUID；这一接口只能在同一 Python 进程中传递报文，不能把另一进程直接当成 CAN 接收者。后端通过进程内 Python API 获取事件与 JSON，而不是跨进程监听虚拟 CAN。所有总线操作均为内存模拟。引擎通过 context manager 或 `close()` 显式关闭所有 bus。

## 3. Python API

```python
from engine import TestEngine, list_cases

catalog = list_cases()
with TestEngine(seed=42, device_id="virtual-001") as engine:
    print(engine.get_vehicle_state())  # 推进虚拟时钟，读取遥测
    engine.inject_fault("bluetooth_timeout")
    failure = engine.run(["CAB-BT-001", "CAB-BT-004"], run_id="run-demo")
    assert failure["failed"] == 1
    assert failure["passed"] == 1
    engine.clear_faults()
    recovered = engine.run(["CAB-BT-001"], on_event=print)
    assert recovered["status"] == "passed"
    engine.export_report("reports/recovered.json")
```

| 方法 | 返回 / 行为 |
|---|---|
| `list_cases()` | 全部预注册元数据：id、name、module、priority、preconditions、steps、expected、script_ref、description、assertion_version、assertion_revision、assertion_fingerprint、engine_semantics_version |
| `TestEngine(seed=42, device_id="virtual-001")` | 创建本地监控实例 |
| `engine.get_vehicle_state(advance=True)` | 遥测结构；默认推进一虚拟秒。false 时仅取快照 |
| `engine.tick(count=1)` | 推进指定虚拟秒数（1..600） |
| `engine.get_history(limit=None)` | 时间顺序历史遥测快照，默认最多 300 |
| `engine.get_can_history(limit=None)` | CAN 接收帧历史，默认最多 1200 |
| `engine.inject_fault(name, config=None)` | 注入注册虚拟故障 |
| `engine.set_faults(list_or_mapping)` | 原子验证并替换故障集合（列表或映射）|
| `engine.get_faults()` | 已配置故障映射 |
| `engine.clear_faults()` | 清除模拟故障、恢复本地状态 |
| `engine.reset()` | 重置监控实例状态、种子、时钟和历史 |
| `engine.run(case_ids, run_id=None, on_event=None, *, case_delay_s=0.0, timeout_s=None, case_timeout_s=10.0, expected_revisions=None)` | 同步执行，返回摘要；仅接受注册 ID；可校验任务快照中的已锁定断言版本；同实例不允许并发 run |
| `await engine.run_async(...)` | asyncio 线程桥接；避免阻塞调用者事件循环；取消为协作式 |
| `engine.status / engine.latest_run` | 当前状态与最近摘要的复制值 |
| `engine.get_run(run_id=None)` / `get_results(run_id=None)` / `get_logs(run_id=None)` | 查询最近任务及结果/日志；持久化历史由后端管理 |
| `engine.cancel()` | 线程安全协作式取消；尚未运行的用例记录 cancelled |
| `engine.export_report(path, summary=None)` | 写入本地 JSON 报告 |
| `engine.close()` | 释放监控总线，安全重复调用 |

`case_delay_s` 可选演示等待，用于 UI 进度与取消交互；默认无人为延迟。超时或取消在虚拟用例之间及等待阶段检测；执行逻辑是预注册、有界、内存非阻塞操作，不支持强杀任意 Python 代码。

### 回调及结果

回调统一：`{"type":"run.progress"|"run.log"|"telemetry","run_id": "...", "timestamp": "...","data": {...}}`。日志 data 为 case_id/message/level；进度 data 为 total/passed/failed/cancelled/errors/progress/status，单用例完成时另有 case_id/case_status/completed；telemetry 为当前场景模拟快照。回调异常被单独保存在 callback_errors，不改变实际断言结果。

摘要至少包括 run_id、status、results、started_at、finished_at、duration_ms、total、passed、failed、cancelled、errors、progress、simulated、device_id、seed、faults。单用例结果包括 run_id、case_id、case_name、module、status、expected、actual、error_message、duration_ms、started_at、finished_at、logs。状态 passed/failed/cancelled/error；只有实际与独立预期不一致才是 failed。输入/配置异常在运行之前阻止执行。

```json
{
  "case_id": "CAB-BT-001",
  "status": "failed",
  "expected": true,
  "actual": false,
  "error_message": "实际观察值与注册断言预期不一致"
}
```

### v0.2：断言快照与复测证据

每个注册脚本在目录和结果中均提供一致的身份字段：

| 字段 | 含义 |
|---|---|
| `script_ref` | 注册脚本的稳定 ID，不是可编辑业务用例 ID |
| `assertion_version` | 人工维护的断言版本，例如 "1" |
| `engine_semantics_version` | 模拟器语义版本，例如 "1" |
| `assertion_revision` | 64 位小写 SHA-256，用于快照与比较 |
| `assertion_fingerprint` | assertion_revision 的同值别名 |

revision 由版本化规范、注册脚本 ID、注册期望值（保留 JSON 类型）、实际观察函数 AST（排除注册装饰器和文档字符串）、模拟器/状态/故障校验/DBC 代码和定义的语义指纹，以及断言判定规则版本组成。代码的行号、路径、空白、换行、显示名称、说明、优先级、运行 ID、设备 ID、随机种子和故障配置不进入断言身份。摘要另有 `planned_assertions`、`seed`、`device_id`、`fault_config`，供业务层保留测试条件；不同故障条件仍可用于判断**同一断言**在故障清除后是否真正通过，报告须注明条件差异。版本不是签名，也不意味着不同运行环境的结果必然等价。

建立任务时，应保存业务用例 ID、`script_ref`、`assertion_revision` 及当时快照。重试须沿用原脚本版本；若版本已经不可用，拒绝执行或明确创建新版本任务，不得自动替换执行定义：

```python
from engine import TestEngine, list_cases
catalog = {case["script_ref"]: case for case in list_cases()}
pinned = {"CAB-BT-001": catalog["CAB-BT-001"]["assertion_revision"]}
with TestEngine() as runner:
    runner.inject_fault("bluetooth_timeout")
    before = runner.run(["CAB-BT-001"], expected_revisions=pinned)
    runner.clear_faults()
    after = runner.run(["CAB-BT-001"], expected_revisions=pinned)
    assert before["results"][0]["status"] == "failed"
    assert after["results"][0]["status"] == "passed"
    assert before["results"][0]["assertion_revision"] == after["results"][0]["assertion_revision"]
```

`expected_revisions` 非空参数须完整覆盖本次选择的注册 ID，任何缺少、额外或不匹配的版本都会在运行前触发 ValueError；不会执行不同定义的脚本。历史无版本证据的数据应保守标为不可比，不能用现有目录版本追填为历史真实断言。维护者修改断言预期/行为时应递增 assertion_version，修改模拟/判定逻辑时更新相应语义版本；自动摘要同时会识别源码与 DBC 的变化。当前实现需交付源码和 DBC，进程启动后代码视作不变，发版时需重启，不支持只发布 pyc 或热改代码。Python 3.12 为验证目标；源码摘要不负责证明第三方依赖版本或机器环境相同。

每个结果进一步包含：

- `execution_started`：已进入测试观察函数（取消发生在准备阶段时为 false）。
- `assertion_completed`：仅有效 passed/failed 结果为 true。
- `outcome_kind`：assertion / cancelled / infrastructure_error。即便取消或超时发生在实际观察后，仍不构成有效断言。

因此只有同业务用例、可比的同脚本同断言 revision，且明确 failed → passed，才可计为修复；passed → failed 才可计为回归。cancelled、基础设施 error、未执行和不同版本均不能伪装成失败、通过或修复。Allure 结果历史分组也按 assertion_revision 区分版本。

## 4. 故障场景

| 故障 ID | 机制 | 可用参数 | 基准用例 / 检测用例 |
|---|---|---|---|
| bluetooth_timeout | 连接请求不成功并产生超时告警 | 无 | CAB-BT-001 / CAB-BT-004 |
| hvac_feedback | 显示温度反馈冻结，目标和实际不一致 | 无 | CAB-HVAC-001 / CAB-HVAC-004 |
| battery_overheat | 注入高温，产生过热告警 | temperature_c: 60..120，默认 88 | BAT-TEMP-001 / BAT-TEMP-002 |
| can_drop | 丢弃本轮所有虚拟 CAN 帧，3 tick 后超时 | 无 | CAN-TIME-001 / CAN-TIME-002 |
| sensor_anomaly | 电流数据超出正常阈值 | current_a: 300..1000，默认 950 | BAT-SENSOR-001 / BAT-SENSOR-002 |
| device_offline | 模拟设备离线、停止发送帧 | 无 | SYS-OFF-001 / SYS-OFF-002 |
| signal_delay | 延迟虚拟报文交付, 可预测到达 | ticks: 整数 1..10，默认 3 | CAN-DBC-001 / CAN-DELAY-001 |

例如：

```bash
python -m engine run BAT-TEMP-001 --fault-config '{"battery_overheat":{"temperature_c":91}}'
```

故障检测测试自身注入对应场景并验证检测路径，故障正常功能测试则在相同外部故障下失败；这种设计区分“发现异常”与“被测功能异常”。多个故障叠加可能令某个检测用例的预期不成立，这时真实记录失败。

## 5. 文件目录

- `engine/simulator.py`：固定虚拟时钟、信号、故障、CAN、历史
- `engine/data/virtual_vehicle.dbc`：原创教学 DBC
- `engine/cases.py`：注册目录、独立期望、实际观测
- `engine/identity.py`：版本化断言身份与模拟语义指纹
- `engine/runner.py`：生命周期/断言/日志/进度/结果、取消和超时
- `engine/report.py`：Allure 2 结果转换
- `engine/__main__.py`：CLI
- `engine/tests/`：参数化场景、API/错误/故障回归
- [信号表](signals.md) · [用例目录](cases.md) · [验证记录](verification.md)

## 6. 开源依赖

实际使用 Python 3.12、[python-can](https://github.com/hardbyte/python-can)、[cantools](https://github.com/cantools/cantools)、[Pytest](https://github.com/pytest-dev/pytest) 和 [Allure Pytest](https://github.com/allure-framework/allure-python)；项目引擎代码及 DBC 为自行实现，不直接复制上游源码。安装的第三方依赖各自遵循其发布包许可证。

### 并发执行约定（v0.3）

不同虚拟设备可以由独立的 TestEngine 实例在独立线程中同时运行。一个实例内部仍以运行锁限制同一时间只执行一个任务；业务调度器必须维护每个活动设备/任务对应的实例，不能用一个实例并发执行多个任务。每个实例及每个执行用例拥有单独的 UUID 虚拟 CAN 通道（独立发送端和接收端）。DBC 为同一份只读模型，数据状态、固定种子、故障及取消事件不共享。

调度器需将取消请求准确路由到指定任务实例的 cancel()，并在工作线程退出时关闭该实例（使用 with TestEngine(...) 或 try/finally）。监控实例的故障更新不会改变已捕获测试条件的在途任务；新任务读取新配置。引擎不创建后台工作线程、不分配业务设备资源，业务侧负责最大线程数、每设备互斥、任务状态持久化，以及关闭时等待线程结束。

测试 engine/tests/test_concurrent_devices.py 通过屏障或事件同步证明真实并行执行、各自的 CAN 接收帧、故障注入及取消隔离、监控快照、总线和工作线程全部释放；不依赖基于时间估计的重叠判定。它验证引擎边界而不是后端调度策略，实际并行调度还需后端与端到端测试验证。
