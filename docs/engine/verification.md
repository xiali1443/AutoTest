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

## v0.2 复验（独立 QA 后返工）

仍为 Dot 云端 Linux、Python 3.12.16、python-can 4.6.1、cantools 46.0.0、Pytest 9.2.0、allure-pytest 2.16.2；未使用用户 Windows 电脑或实车硬件。

| 实际命令 | 实际结果 |
|---|---|
| `python -m pytest engine/tests -q --tb=short --alluredir /tmp/autotest-v02-engine-pytest-allure` | **71 passed in 1.32s**，退出码 0 |
| `python -m engine run --all --output /tmp/autotest-v02-engine-baseline.json` | 41/41 passed，退出码 0，本次 56ms |
| `python -m engine run CAB-BT-001 CAB-BT-004 --fault bluetooth_timeout --output /tmp/autotest-v02-engine-fault.json --alluredir /tmp/autotest-v02-engine-cli-allure` | 1 passed / 1 failed，退出码 1（预期故障演示）|
| `python -m engine run CAB-BT-001 --output /tmp/autotest-v02-engine-recovered.json` | 1/1 passed，退出码 0 |

保留原始 62 项测试，另增 9 项身份与复测验收测试：

1. 41 个注册版本身份唯一，跨进程 hash seed 变化不影响 revision。
2. 显示标签修改不改变身份；引擎实际预期类型/值、观察函数、断言或语义版本修改会改变身份。
3. 缺失、额外、错误的任务快照 revision 在任何执行和事件之前拒绝。
4. 蓝牙正常断言在故障下注入后失败，检测用例通过，清除故障后同脚本恢复通过。
5. 设备、随机种子及故障改变时断言身份不变。
6. 一项正常完成后取消其他项，再重试全部通过；被取消项无有效断言，不能计修复。
7. 注入仅测试用的虚拟夹具启动异常，结果是 infrastructure_error，非明确断言失败；同版本重试通过。
8. 超时与观察过程中取消均不构成有效断言。
9. 在独立临时源码副本中，以不同路径及 CRLF 换行导入 revision 一致；改变虚拟蓝牙模拟源码使 revision 变化。该项不是在 Windows 执行，仅验证路径及换行的独立性。

真实 CLI 中，正常蓝牙断言 CAB-BT-001 注入故障后失败、清除后通过，两个结果的 assertion_revision 均为：

`dd3ebef6b744469d858a67350e672fed8f7b459bc04e1e7294f09517329be474`

故障检测脚本 CAB-BT-004 有独立 revision `162d3620333e8cd74b572a3e5a9f322f2f3381c47af46219b19f6096f6047f60`，不是原功能断言的替代品。两者实际执行输入分别为已记录的 bluetooth_timeout 和无故障配置；本次验证没有改变原 41 项断言实现。

### Windows 迁移后复验

经用户授权，将云端引擎返工的七个文件恢复到独立 Windows AutoTest v0.2 项目。Windows Python 3.12.8、python-can 4.6.1、cantools 46.0.0、Pytest 9.2.0，真实执行 `python -m pytest engine/tests -q --tb=short -p no:cacheprovider`（独立临时目录）：**71 passed in 1.06s，退出码 0**。另一轮 Python API 直接验证：41/41 基准断言全部通过；注入蓝牙超时，CAB-BT-001 失败（true 对 false）、CAB-BT-004 检测通过；清除故障后 CAB-BT-001 通过，实际 revision 与上述 Linux 验证完全一致。未连接任何真实车辆或物理设备。

云端工作区重置后，从原始 v0.1 源码及已记录的返工内容重建，Linux 再次真实执行引擎测试 71/71，耗时 1.00s，之后校验 SHA-256 并迁移此补丁。

## v0.3 引擎并发独立复验（Windows）

针对 v0.2 独立 QA 发现后端单工作线程阻塞不同虚拟设备，复查引擎边界。未修改引擎运行逻辑及断言身份；保持 41 个原注册断言和已有 fingerprint。

新增 engine/tests/test_concurrent_devices.py 四项：

1. 两个设备在首个实际遥测事件同步到达屏障，保证两个用例虚拟总线在同一时段存在；设备 A 注入蓝牙超时、过热，设备 B 正常。分别观测并解码 CAN RX 蓝牙连接 0/1、温度 88/30，固定同种子时车速电压一致。
2. 两设备执行中同时阻塞在第一用例完成事件，外部精准取消 A，A 的后续断言未执行，B 三条断言均通过；A 后次重试可正常运行。
3. A 在途任务快照仍使用原始故障配置，更新 A 监控故障后，新任务才使用新配置；同时执行的 B 不受影响。
4. 追踪实际创建的虚拟 CAN 通道，两个监控加两个独立用例一共四个 UUID 通道、每通道两个总线端点；完成及取消后所有通道从 Python-CAN 虚拟注册表移除，两个执行线程退出。

实际 Windows 根目录 .venv 执行结果：

| 命令 | 结果 |
|---|---|
| python -m pytest engine/tests/test_concurrent_devices.py -q --tb=short -p no:cacheprovider | 4 passed in 0.08s，退出码 0 |
| python -m pytest engine/tests -q --tb=short -p no:cacheprovider（独立临时目录，第 1 轮） | 75 passed in 1.18s，退出码 0 |
| 同上（独立临时目录，第 2 轮） | 75 passed in 1.15s，退出码 0 |

这里只验证独立引擎实例的并发与隔离能力。调度器实际并行派发、每设备互斥及退出时工作线程汇合需由业务后端验收覆盖；未连接真实 CAN 或 ECU。
