# 注册测试用例目录（41 项）

| ID | 模块 | 名称 | 优先级 | 注册预期 |
|---|---|---|---|---|
| CAB-BT-001 | cockpit | 蓝牙首次连接 | high | `true` |
| CAB-BT-002 | cockpit | 蓝牙主动断开 | medium | `[true, false]` |
| CAB-BT-003 | cockpit | 蓝牙重连 | high | `[true, false, true]` |
| CAB-BT-004 | cockpit | 蓝牙超时故障检测 | high | `{"connected": false, "timeout": true}` |
| CAB-VOL-001 | cockpit | 音量上限保护 | medium | `100` |
| CAB-VOL-002 | cockpit | 音量下限保护 | medium | `0` |
| CAB-VOL-003 | cockpit | 音量报文一致性 | medium | `37` |
| CAB-HVAC-001 | cockpit | 空调开启与温控反馈 | high | `{"on": true, "temp_c": 24.0, "mismatch": false}` |
| CAB-HVAC-002 | cockpit | 空调温度上下限 | medium | `[16.0, 30.0]` |
| CAB-HVAC-003 | cockpit | 空调关闭信号 | medium | `[1, 0]` |
| CAB-HVAC-004 | cockpit | 空调异常反馈检测 | high | `{"temperature_c": 22.0, "mismatch": true}` |
| CAB-DISP-001 | cockpit | 座舱显示切换 | medium | `[0, 1]` |
| CAB-SEAT-001 | cockpit | 座椅加热级别限值 | medium | `[0, 3]` |
| BODY-DOOR-001 | body | 前左门开启提示 | high | `{"open": true, "alert": true}` |
| BODY-DOOR-002 | body | 四门状态与告警消除 | high | `[true, false, false]` |
| BODY-DOOR-003 | body | 车门状态位隔离 | high | `[0, 1, 1, 0]` |
| BODY-WIN-001 | body | 车窗开度独立反馈 | medium | `[0, 0, 65, 0]` |
| BODY-LAMP-001 | body | 车灯开关 | medium | `[1, 0]` |
| BODY-LOCK-001 | body | 闭门锁车 | high | `true` |
| BODY-LOCK-002 | body | 开门禁止锁车 | high | `false` |
| BODY-BELT-001 | body | 未系安全带告警及恢复 | high | `[true, false]` |
| BAT-LOW-001 | battery | 低电量阈值告警 | high | `[false, true]` |
| BAT-SOC-001 | battery | SOC 边界保护 | medium | `[0.0, 100.0]` |
| BAT-SOC-002 | battery | 行驶消耗 SOC | medium | `0.2` |
| BAT-TEMP-001 | battery | 正常温度范围 | high | `true` |
| BAT-TEMP-002 | battery | 电池过热故障告警 | high | `{"temp_c": 95.0, "warning": true}` |
| BAT-SENSOR-001 | battery | 电流传感器合理性 | high | `true` |
| BAT-SENSOR-002 | battery | 电流越界故障检测 | high | `{"warning": true, "current_a": 900.0}` |
| POWER-SPEED-001 | powertrain | 虚拟车辆速度连续变化 | medium | `[4.8, 9.6, 14.4, 19.2, 24.0]` |
| POWER-BRAKE-001 | powertrain | 减速阶段制动反馈 | high | `{"brake": true, "speed_decreased": true}` |
| CAN-DBC-001 | can | 虚构 DBC 编解码 | high | `{"speed": 9.6, "rpm": 1126}` |
| CAN-DBC-002 | can | CAN 帧标识与长度 | high | `{"0x600": 8, "0x601": 8, "0x602": 5, "0x603": 4}` |
| CAN-TIME-001 | can | CAN 正常接收无超时 | high | `{"frames": 4, "timeout": false}` |
| CAN-TIME-002 | can | CAN 丢帧超时告警 | high | `{"before": false, "after": true, "frames": 0}` |
| CAN-DELAY-001 | can | 延迟报文按虚拟时间到达 | high | `{"counts": [0, 0, 4], "speed": 4.8}` |
| CAN-REPLAY-001 | can | 历史遥测回放顺序 | medium | `{"ticks": [1, 2, 3], "speeds": [4.8, 9.6, 14.4]}` |
| SYS-OFF-001 | system | 设备在线健康检查 | high | `{"online": true, "can_active": true}` |
| SYS-OFF-002 | system | 虚拟设备离线告警 | high | `{"online": false, "warning": true, "frames": 0}` |
| SYS-REC-001 | system | 蓝牙故障清除恢复 | high | `[false, true, true, false]` |
| SYS-REC-002 | system | CAN 掉线恢复 | high | `[true, false, 4]` |
| SYS-RST-001 | system | 虚拟车辆状态重置 | medium | `{"tick": 0, "volume": 12, "bluetooth": false, "faults": []}` |

实际断言定义位于 `engine/cases.py`；每个场景均有独立 Pytest 参数化验证。CLI `python -m engine list` 输出完整机器可读目录。
