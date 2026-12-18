# Python 执行引擎约定

后端使用本地 Python 模块，不通过任意命令解释器执行用户输入。

```python
from engine import TestEngine, list_cases

catalog = list_cases()  # list[dict], stable registered IDs
engine = TestEngine(seed=42)
engine.inject_fault("bluetooth_timeout")  # optional
snapshot = engine.get_vehicle_state()
summary = engine.run([catalog[0]["id"]], run_id="run-001", on_event=print)
engine.clear_faults()
```

具体支持 on_event 回调结构与方法参数以 engine 模块说明为准，集成层负责适配。engine.run 返回 summary 至少含 run_id, status, results, started_at, finished_at。results 中每项符合 API / CaseResult 约定。engine.cancel() 为协作式取消；后端宜放入独立任务线程并限制每设备同时一个任务。

- 每个测试任务使用独立模拟器、独立伪随机种子/虚拟时间，不跨任务污染。
- 调用前验证 case_id 已注册；任意脚本、Shell、通道、设备路径不允许输入。
- get_vehicle_state 返回 Telemetry（可由后端附加设备 ID），速度、电池等由虚拟状态变化驱动。
- inject_fault(name, config=None), clear_faults(), reset() 等用于本地模拟故障。故障测试预期检测成功可以通过，正常功能断言与实际值不一致才失败。
- 时间和日志均 UTC；环境为虚拟模拟，DBC ID 为教学示例。虚拟 CAN 通道只在本进程/本地测试环境内，绝不使用真实 ECU 或物理总线。


## v0.2 QA 修订

注册目录及结果增加断言语义身份，与执行快照契约一致。 详见 [qa-v0.2.md](qa-v0.2.md)。
