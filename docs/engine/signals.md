# 虚拟汽车信号说明

信号仅面向 AutoTest 教学模拟。所有帧 ID 是此虚构模型独立定义；禁止映射至现实车辆或物理总线。DBC 源见 `engine/data/virtual_vehicle.dbc`。

| 虚拟消息 | ID | 长度 | 信号及物理范围 |
|---|---|---|---|
| VirtualPowertrain | 0x600 | 8 bytes | VehicleSpeed (0–250 km/h, 0.1), EngineRPM (0–10000 rpm, 1), Acceleration (-20–20 m/s², 0.1), BrakeActive (0/1) |
| VirtualBattery | 0x601 | 8 bytes | SOC (0–100%, 0.5), Voltage (0–800V, 0.1), Current (-1000–1000A, 0.1), Temperature (-40–120℃, 1) |
| VirtualBody | 0x602 | 5 bytes | DoorFL/FR/RL/RR (0/1), WindowFL/FR/RL/RR (0–100% 开度), LightsOn/VehicleLocked/SeatbeltFastened (0/1) |
| VirtualCabin | 0x603 | 4 bytes | BluetoothConnected/HVACOn/DisplayOn (0/1), Volume (0–100), HVACTemperature (16–30℃, 0.5), SeatHeating (0–3 档) |

字节编码和对应信号的精确位宽/比例请以上述教学 DBC 定义为准；cantools 在发送端编码并在接收端实际解码。原始模拟状态（如 SOC 精确到 0.01%）与 CAN 解码后的量化值（0.5%）可能不同，这是预期量化，不应误报为故障。

## 遥测字段

- `timestamp`：固定虚拟 UTC 时钟
- `device_id`：虚拟设备标识
- `simulated`：固定 true；`online`：模拟设备在线状态
- `virtual_tick`：虚拟时间秒偏移
- `speed_kph` / `rpm` / `acceleration_mps2` / `brake_active`
- `soc_pct` / `voltage_v` / `current_a` / `battery_temp_c`
- `doors`：四个位置的 bool；`windows`：相同位置的 0..100 开度
- `lights_on` / `locked` / `seatbelt_fastened`
- `bluetooth_connected` / `volume` / `hvac_on` / `hvac_temp_c` / `seat_heating` / `display_on`
- `alerts`：注册告警代码列表
- `faults`：当前故障 ID 列表
- `can_frames`：本虚拟 tick 实际接收的 CAN 帧，`timestamp/id/data/signal/direction/signals`，延迟/丢帧时可能为空

告警代码包括 DOOR_OPEN、SEATBELT_UNFASTENED、LOW_BATTERY、BATTERY_OVERHEAT、SENSOR_ANOMALY、BLUETOOTH_TIMEOUT、HVAC_MISMATCH、DEVICE_OFFLINE、CAN_TIMEOUT。状态模型不是车辆物理/功能安全模型，只用于可重复、离线运行的软件测试演示。
