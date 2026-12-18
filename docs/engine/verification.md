# 实际验证记录

环境：Dot 云端 Linux 沙箱，Python 3.12.16。依赖安装实际成功：python-can 4.6.1、cantools 46.0.0、Pytest 9.2.0、allure-pytest 2.16.2。

| 实际命令 | 实际结果 |
|---|---|
| `python -m pytest engine/tests -q --alluredir /tmp/autotest-engine-pytest-allure-final` | 62 passed in 0.42s |
| `python -m engine run --all --output /tmp/autotest-engine-baseline.json` | 41/41 passed，failed=0，errors=0，退出码 0；此次执行耗时 49ms |
| `python -m engine run CAB-BT-001 CAB-BT-004 --fault bluetooth_timeout --output /tmp/autotest-engine-fault.json --alluredir /tmp/autotest-engine-cli-allure` | 1 passed / 1 failed；退出码 1，属于预期的功能故障演示；实际生成了失败和通过的结构化记录及 Allure 附件 |
| `python -m engine run CAB-BT-001 --output /tmp/autotest-engine-recovered.json` | 1/1 passed，退出码 0 |

实际故障演示的关键断言：

- CAB-BT-001：expected=true，actual=false，failed。
- CAB-BT-004：expected={"connected":false,"timeout":true}，actual 同预期，passed。

Pytest 包含 41 个参数化真实断言、独立虚拟 CAN 通道、固定种子复现、历史回放、七种故障的功能失败与检测通过及清除后恢复、配置原子校验、注册 ID 校验、回调、取消、超时、报告附件、隔离、异步查询及异步取消。记录中的耗时是这一次本地实际运行数据，不代表真实车辆测试性能或长期 SLA。

## 尚未覆盖

- 未连接真实 CAN/ECU/车辆（明确排除，不是待完成任务）。
- 不模拟真实车辆网络时序、物理模型、DBC 厂商协议或安全认证。
- 已验证 Allure 结果及附件格式；未运行外部 Allure 报告网页生成工具。
- 引擎不负责用户认证、历史持久化与浏览器实时连接，属于后端/集成模块范围。
