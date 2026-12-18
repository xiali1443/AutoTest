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
| `list_cases()` | 全部预注册元数据：id、name、module、priority、preconditions、steps、expected、script_ref、description |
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
| `engine.run(case_ids, run_id=None, on_event=None, *, case_delay_s=0.0, timeout_s=None, case_timeout_s=10.0)` | 同步执行，返回摘要；仅接受注册 ID；同实例不允许并发 run |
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
- `engine/runner.py`：生命周期/断言/日志/进度/结果、取消和超时
- `engine/report.py`：Allure 2 结果转换
- `engine/__main__.py`：CLI
- `engine/tests/`：参数化场景、API/错误/故障回归
- [信号表](signals.md) · [用例目录](cases.md) · [验证记录](verification.md)

## 6. 开源依赖

实际使用 Python 3.12、[python-can](https://github.com/hardbyte/python-can)、[cantools](https://github.com/cantools/cantools)、[Pytest](https://github.com/pytest-dev/pytest) 和 [Allure Pytest](https://github.com/allure-framework/allure-python)；项目引擎代码及 DBC 为自行实现，不直接复制上游源码。安装的第三方依赖各自遵循其发布包许可证。
