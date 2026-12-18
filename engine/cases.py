"""Static allow-list of executable tests; business API never executes user code."""
from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
from typing import Any, Callable

from .simulator import VirtualVehicle
from .identity import ENGINE_SEMANTICS_VERSION, assertion_revision


@dataclass(frozen=True)
class Case:
    id: str
    name: str
    module: str
    priority: str
    steps: tuple[str, ...]
    expected: Any
    observe: Callable[[VirtualVehicle], Any]
    assertion_version: str = "1"

    def identity(self) -> dict:
        revision = assertion_revision(self.id, self.assertion_version, self.expected, self.observe)
        return {
            "script_ref": self.id,
            "assertion_version": self.assertion_version,
            "assertion_revision": revision,
            "assertion_fingerprint": revision,
            "engine_semantics_version": ENGINE_SEMANTICS_VERSION,
        }

    def metadata(self):
        return {
            "id": self.id, "name": self.name, "module": self.module, "priority": self.priority,
            "preconditions": "独立虚拟车辆，固定种子、初始状态；场景故障按步骤配置",
            "steps": list(self.steps), "expected": deepcopy(self.expected),
            "description": "；".join(self.steps), **self.identity(),
        }


_CASES: dict[str, Case] = {}


def register(id, name, module, priority, steps, expected, *, assertion_version="1"):
    def add(fn):
        if id in _CASES:
            raise ValueError(f"Duplicate registered ID {id}")
        if not isinstance(assertion_version, str) or not assertion_version:
            raise ValueError("Registered assertion version must be a nonempty string")
        _CASES[id] = Case(id, name, module, priority, tuple(steps), expected, fn, assertion_version)
        return fn
    return add


@register("CAB-BT-001", "蓝牙首次连接", "cockpit", "high", ["请求蓝牙连接", "观察连接状态"], True)
def bluetooth_connect(v):
    v.set_bluetooth(True)
    return v.tick()["bluetooth_connected"]


@register("CAB-BT-002", "蓝牙主动断开", "cockpit", "medium", ["首次连接", "主动断开", "记录状态"], [True, False])
def bluetooth_disconnect(v):
    v.set_bluetooth(True)
    first = v.tick()["bluetooth_connected"]
    v.set_bluetooth(False)
    return [first, v.tick()["bluetooth_connected"]]


@register("CAB-BT-003", "蓝牙重连", "cockpit", "high", ["连接", "断开", "重连"], [True, False, True])
def bluetooth_reconnect(v):
    observations = []
    for target in (True, False, True):
        v.set_bluetooth(target)
        observations.append(v.tick()["bluetooth_connected"])
    return observations


@register("CAB-BT-004", "蓝牙超时故障检测", "cockpit", "high", ["注入蓝牙超时", "尝试连接", "检查连接状态和告警"], {"connected": False, "timeout": True})
def bluetooth_timeout(v):
    v.inject_fault("bluetooth_timeout")
    v.set_bluetooth(True)
    return {"connected": v.state.bluetooth_connected, "timeout": "BLUETOOTH_TIMEOUT" in v.alerts()}


@register("CAB-VOL-001", "音量上限保护", "cockpit", "medium", ["设置音量为 130", "读取受限音量"], 100)
def volume_upper(v):
    v.set_volume(130)
    return v.state.volume


@register("CAB-VOL-002", "音量下限保护", "cockpit", "medium", ["设置音量为 -15", "读取受限音量"], 0)
def volume_lower(v):
    v.set_volume(-15)
    return v.state.volume


@register("CAB-VOL-003", "音量报文一致性", "cockpit", "medium", ["设置正常音量为 37", "推进虚拟时钟", "读取 CAN 接收端音量"], 37)
def volume_can(v):
    v.set_volume(37)
    v.tick()
    return v.decoded_signals.get("Volume")


@register("CAB-HVAC-001", "空调开启与温控反馈", "cockpit", "high", ["开启空调，设定 24℃", "检查状态和反馈温度"], {"on": True, "temp_c": 24.0, "mismatch": False})
def hvac_feedback(v):
    v.set_hvac(True, 24)
    return {"on": v.state.hvac_on, "temp_c": v.state.hvac_temp_c, "mismatch": "HVAC_MISMATCH" in v.alerts()}


@register("CAB-HVAC-002", "空调温度上下限", "cockpit", "medium", ["设定 8℃", "设定 35℃", "读取限值"], [16.0, 30.0])
def hvac_range(v):
    v.set_hvac(True, 8)
    low = v.state.hvac_temp_c
    v.set_hvac(True, 35)
    return [low, v.state.hvac_temp_c]


@register("CAB-HVAC-003", "空调关闭信号", "cockpit", "medium", ["开启", "关闭", "核验 CAN 反馈"], [1, 0])
def hvac_off(v):
    v.set_hvac(True, 22)
    v.tick()
    active = v.decoded_signals.get("HVACOn")
    v.set_hvac(False)
    v.tick()
    return [active, v.decoded_signals.get("HVACOn")]


@register("CAB-HVAC-004", "空调异常反馈检测", "cockpit", "high", ["注入温度反馈故障", "设定 27℃", "读取温度及告警"], {"temperature_c": 22.0, "mismatch": True})
def hvac_detect(v):
    v.inject_fault("hvac_feedback")
    v.set_hvac(True, 27)
    return {"temperature_c": v.state.hvac_temp_c, "mismatch": "HVAC_MISMATCH" in v.alerts()}


@register("CAB-DISP-001", "座舱显示切换", "cockpit", "medium", ["关闭显示", "启动显示", "读取 CAN 状态"], [0, 1])
def display(v):
    v.set_display(False)
    v.tick()
    off = v.decoded_signals.get("DisplayOn")
    v.set_display(True)
    v.tick()
    return [off, v.decoded_signals.get("DisplayOn")]


@register("CAB-SEAT-001", "座椅加热级别限值", "cockpit", "medium", ["设置 -1 档", "设置 5 档", "核验合法级别"], [0, 3])
def seat_heating(v):
    v.set_seat_heating(-1)
    low = v.state.seat_heating
    v.set_seat_heating(5)
    return [low, v.state.seat_heating]


@register("BODY-DOOR-001", "前左门开启提示", "body", "high", ["开启前左门", "检查位状态与告警"], {"open": True, "alert": True})
def door_alert(v):
    v.set_door("front_left", True)
    return {"open": v.state.doors["front_left"], "alert": "DOOR_OPEN" in v.alerts()}


@register("BODY-DOOR-002", "四门状态与告警消除", "body", "high", ["开启右后门", "关闭右后门", "检查告警消除和其他车门未污染"], [True, False, False])
def door_close(v):
    v.set_door("rear_right", True)
    opened = "DOOR_OPEN" in v.alerts()
    v.set_door("rear_right", False)
    return [opened, "DOOR_OPEN" in v.alerts(), any(v.state.doors.values())]


@register("BODY-DOOR-003", "车门状态位隔离", "body", "high", ["仅开启前右与后左", "读取各门 CAN 位"], [0, 1, 1, 0])
def door_can_bits(v):
    v.set_door("front_right", True)
    v.set_door("rear_left", True)
    v.tick()
    return [v.decoded_signals.get(key) for key in ("DoorFL", "DoorFR", "DoorRL", "DoorRR")]


@register("BODY-WIN-001", "车窗开度独立反馈", "body", "medium", ["后左窗开启至 65%", "确认其他窗保持关闭"], [0, 0, 65, 0])
def windows(v):
    v.set_window("rear_left", 65)
    v.tick()
    return [v.decoded_signals.get(key) for key in ("WindowFL", "WindowFR", "WindowRL", "WindowRR")]


@register("BODY-LAMP-001", "车灯开关", "body", "medium", ["开启车灯", "关闭车灯", "核验虚拟 CAN"], [1, 0])
def lights(v):
    v.set_lights(True)
    v.tick()
    on = v.decoded_signals.get("LightsOn")
    v.set_lights(False)
    v.tick()
    return [on, v.decoded_signals.get("LightsOn")]


@register("BODY-LOCK-001", "闭门锁车", "body", "high", ["确认四门关闭", "请求锁车", "读取锁定状态"], True)
def lock_closed(v):
    v.set_locked(True)
    return v.state.locked


@register("BODY-LOCK-002", "开门禁止锁车", "body", "high", ["开启前右门", "请求锁车", "读取状态"], False)
def lock_open(v):
    v.set_door("front_right", True)
    v.set_locked(True)
    return v.state.locked


@register("BODY-BELT-001", "未系安全带告警及恢复", "body", "high", ["解开安全带", "重新系好", "检查告警状态"], [True, False])
def seatbelt(v):
    v.set_seatbelt(False)
    warning = "SEATBELT_UNFASTENED" in v.alerts()
    v.set_seatbelt(True)
    return [warning, "SEATBELT_UNFASTENED" in v.alerts()]


@register("BAT-LOW-001", "低电量阈值告警", "battery", "high", ["SOC 设置 16%", "SOC 设置 15%", "检查阈值包含边界"], [False, True])
def battery_low(v):
    v.set_soc(16)
    high = "LOW_BATTERY" in v.alerts()
    v.set_soc(15)
    return [high, "LOW_BATTERY" in v.alerts()]


@register("BAT-SOC-001", "SOC 边界保护", "battery", "medium", ["SOC 设置 -5%", "SOC 设置 105%", "读取限值"], [0.0, 100.0])
def soc_bounds(v):
    v.set_soc(-5)
    lower = v.state.soc_pct
    v.set_soc(105)
    return [lower, v.state.soc_pct]


@register("BAT-SOC-002", "行驶消耗 SOC", "battery", "medium", ["记录初始 SOC", "推进 10 秒", "计算电量差"], 0.2)
def soc_drain(v):
    initial = v.state.soc_pct
    v.tick(10)
    return round(initial - v.state.soc_pct, 2)


@register("BAT-TEMP-001", "正常温度范围", "battery", "high", ["推进 8 秒", "检查正常温度范围 20-45℃"], True)
def temperature_normal(v):
    state = v.tick(8)
    return 20 <= state["battery_temp_c"] <= 45 and "BATTERY_OVERHEAT" not in state["alerts"]


@register("BAT-TEMP-002", "电池过热故障告警", "battery", "high", ["注入模拟过热 95℃", "推进 1 秒", "检查温度和告警"], {"temp_c": 95.0, "warning": True})
def temperature_detect(v):
    v.inject_fault("battery_overheat", {"temperature_c": 95})
    state = v.tick()
    return {"temp_c": state["battery_temp_c"], "warning": "BATTERY_OVERHEAT" in state["alerts"]}


@register("BAT-SENSOR-001", "电流传感器合理性", "battery", "high", ["推进 10 秒", "检查电流范围与告警"], True)
def current_normal(v):
    state = v.tick(10)
    return 0 <= state["current_a"] < 300 and "SENSOR_ANOMALY" not in state["alerts"]


@register("BAT-SENSOR-002", "电流越界故障检测", "battery", "high", ["模拟异常电流 900A", "检查告警和 CAN 反馈"], {"warning": True, "current_a": 900.0})
def sensor_detect(v):
    v.inject_fault("sensor_anomaly", {"current_a": 900})
    v.tick()
    return {"warning": "SENSOR_ANOMALY" in v.alerts(), "current_a": v.decoded_signals.get("Current")}


@register("POWER-SPEED-001", "虚拟车辆速度连续变化", "powertrain", "medium", ["推进 5 秒", "读取每秒车速"], [4.8, 9.6, 14.4, 19.2, 24.0])
def speed_ramp(v):
    return [v.tick()["speed_kph"] for _ in range(5)]


@register("POWER-BRAKE-001", "减速阶段制动反馈", "powertrain", "high", ["推进到巡航结束", "推进一秒进入减速", "检查制动状态与速度下降"], {"brake": True, "speed_decreased": True})
def brake(v):
    before = v.tick(27)["speed_kph"]
    state = v.tick()
    return {"brake": state["brake_active"], "speed_decreased": state["speed_kph"] < before}


@register("CAN-DBC-001", "虚构 DBC 编解码", "can", "high", ["推进 2 秒", "读取接收端车速及转速"], {"speed": 9.6, "rpm": 1126})
def can_decode(v):
    v.tick(2)
    speed = v.decoded_signals.get("VehicleSpeed")
    return {"speed": round(speed, 1) if speed is not None else None, "rpm": v.decoded_signals.get("EngineRPM")}


@register("CAN-DBC-002", "CAN 帧标识与长度", "can", "high", ["推进 1 秒", "记录所有虚拟接收帧 ID 与数据长度"], {"0x600": 8, "0x601": 8, "0x602": 5, "0x603": 4})
def frame_format(v):
    return {f["id"]: len(bytes.fromhex(f["data"])) for f in v.tick()["can_frames"]}


@register("CAN-TIME-001", "CAN 正常接收无超时", "can", "high", ["连续推进 5 秒", "检查接收数量和超时"], {"frames": 4, "timeout": False})
def can_healthy(v):
    state = v.tick(5)
    return {"frames": len(state["can_frames"]), "timeout": "CAN_TIMEOUT" in state["alerts"]}


@register("CAN-TIME-002", "CAN 丢帧超时告警", "can", "high", ["注入全部报文丢失", "推进 2 秒与 3 秒", "检查超时阈值"], {"before": False, "after": True, "frames": 0})
def can_timeout(v):
    v.inject_fault("can_drop")
    before = "CAN_TIMEOUT" in v.tick(2)["alerts"]
    after = v.tick()
    return {"before": before, "after": "CAN_TIMEOUT" in after["alerts"], "frames": len(after["can_frames"])}


@register("CAN-DELAY-001", "延迟报文按虚拟时间到达", "can", "high", ["注入 2 tick 延迟", "推进三次", "核验到达数量及迟到帧的原始速度"], {"counts": [0, 0, 4], "speed": 4.8})
def can_delay(v):
    v.inject_fault("signal_delay", {"ticks": 2})
    counts = [len(v.tick()["can_frames"]) for _ in range(3)]
    speed = v.decoded_signals.get("VehicleSpeed")
    return {"counts": counts, "speed": round(speed, 1) if speed is not None else None}


@register("CAN-REPLAY-001", "历史遥测回放顺序", "can", "medium", ["推进 3 秒", "读取最近 3 条回放"], {"ticks": [1, 2, 3], "speeds": [4.8, 9.6, 14.4]})
def replay(v):
    v.tick(3)
    history = v.replay(limit=3)
    return {"ticks": [x["virtual_tick"] for x in history], "speeds": [x["speed_kph"] for x in history]}


@register("SYS-OFF-001", "设备在线健康检查", "system", "high", ["推进 1 秒", "检查设备在线且有 CAN 数据"], {"online": True, "can_active": True})
def online(v):
    state = v.tick()
    return {"online": state["online"], "can_active": bool(state["can_frames"])}


@register("SYS-OFF-002", "虚拟设备离线告警", "system", "high", ["模拟设备离线", "推进 3 秒", "检查离线告警与停止发送"], {"online": False, "warning": True, "frames": 0})
def offline(v):
    v.inject_fault("device_offline")
    state = v.tick(3)
    return {"online": state["online"], "warning": "DEVICE_OFFLINE" in state["alerts"], "frames": len(state["can_frames"])}


@register("SYS-REC-001", "蓝牙故障清除恢复", "system", "high", ["模拟蓝牙超时", "检查失败", "清除故障并重新连接", "检查恢复"], [False, True, True, False])
def recover_bluetooth(v):
    v.inject_fault("bluetooth_timeout")
    v.set_bluetooth(True)
    before = [v.state.bluetooth_connected, "BLUETOOTH_TIMEOUT" in v.alerts()]
    v.clear_faults()
    v.set_bluetooth(True)
    return before + [v.state.bluetooth_connected, "BLUETOOTH_TIMEOUT" in v.alerts()]


@register("SYS-REC-002", "CAN 掉线恢复", "system", "high", ["注入丢帧并等待超时", "清除故障", "等待接收并确认超时消失"], [True, False, 4])
def recover_can(v):
    v.inject_fault("can_drop")
    warning = "CAN_TIMEOUT" in v.tick(3)["alerts"]
    v.clear_faults()
    after = v.tick()
    return [warning, "CAN_TIMEOUT" in after["alerts"], len(after["can_frames"])]


@register("SYS-RST-001", "虚拟车辆状态重置", "system", "medium", ["修改座舱状态与虚拟时钟", "重置", "核对初始值"], {"tick": 0, "volume": 12, "bluetooth": False, "faults": []})
def reset(v):
    v.set_volume(65)
    v.set_bluetooth(True)
    v.tick(3)
    v.reset()
    state = v.snapshot()
    return {"tick": state["virtual_tick"], "volume": state["volume"], "bluetooth": state["bluetooth_connected"], "faults": state["faults"]}


def list_cases() -> list[dict]:
    return [case.metadata() for case in _CASES.values()]


def get_case(case_id: str) -> Case:
    try:
        return _CASES[case_id]
    except KeyError:
        raise ValueError(f"Unknown registered case: {case_id}") from None
