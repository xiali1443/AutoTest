"""Deterministic vehicle simulator: no physical CAN, sockets, or hardware interfaces."""
from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from random import Random
from uuid import uuid4

import can
import cantools

DOORS = ("front_left", "front_right", "rear_left", "rear_right")
FAULTS = {
    "bluetooth_timeout": "Bluetooth connection times out",
    "hvac_feedback": "HVAC temperature feedback sticks",
    "battery_overheat": "Battery simulator emits elevated temperature",
    "can_drop": "Virtual CAN frames are dropped",
    "sensor_anomaly": "Simulated current sensor is out of normal range",
    "device_offline": "Virtual device stops transmitting",
    "signal_delay": "Frames arrive after a configurable number of virtual ticks",
}
SIM_EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)


def validate_fault(name: str, config: dict | None = None) -> dict:
    if name not in FAULTS:
        raise ValueError(f"Unknown simulated fault: {name}")
    if config is not None and not isinstance(config, dict):
        raise ValueError("Fault config must be an object")
    settings = dict(config or {})
    allowed = {
        "signal_delay": {"ticks"},
        "battery_overheat": {"temperature_c"},
        "sensor_anomaly": {"current_a"},
    }.get(name, set())
    if settings.keys() - allowed:
        raise ValueError(f"Unsupported settings for {name}: {settings.keys() - allowed}")
    for key, val in settings.items():
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            raise ValueError(f"{key} must be numeric")
        if key == "ticks" and not (isinstance(val, int) and 1 <= val <= 10):
            raise ValueError("ticks must be an integer between 1 and 10")
        if key == "temperature_c" and not 60 <= val <= 120:
            raise ValueError("temperature_c must be between 60 and 120")
        if key == "current_a" and not 300 <= val <= 1000:
            raise ValueError("current_a must be between 300 and 1000")
    return settings


@lru_cache(maxsize=1)
def _dbc():
    return cantools.database.load_file(Path(__file__).parent / "data" / "virtual_vehicle.dbc")


@dataclass
class VehicleState:
    speed_kph: float = 0.0
    rpm: int = 800
    acceleration_mps2: float = 0.0
    brake_active: bool = False
    soc_pct: float = 80.0
    voltage_v: float = 382.0
    current_a: float = 12.0
    battery_temp_c: float = 31.0
    doors: dict[str, bool] = field(default_factory=lambda: dict.fromkeys(DOORS, False))
    windows: dict[str, int] = field(default_factory=lambda: dict.fromkeys(DOORS, 0))
    lights_on: bool = False
    locked: bool = False
    seatbelt_fastened: bool = True
    bluetooth_connected: bool = False
    volume: int = 12
    hvac_on: bool = False
    hvac_temp_c: float = 22.0
    seat_heating: int = 0
    display_on: bool = True


class VirtualVehicle:
    """Clock advances by exactly one second per tick. One TX and RX VirtualBus share a UUID channel.

    The simulator and observer coexist in one process; python-can's virtual
    interface is process-local. UUID channels isolate instances and fixtures.
    """

    def __init__(self, seed: int = 42, device_id: str = "virtual-001", *, history_limit: int = 300):
        self.seed = seed
        self.device_id = device_id
        self._rng = Random(seed)
        self.state = VehicleState()
        self.tick_count = 0
        self.faults: dict[str, dict] = {}
        self._last_bt_timeout = False
        self._hvac_target = self.state.hvac_temp_c
        self._channel = f"autotest-educational-{uuid4().hex}"
        self._tx = can.Bus(interface="virtual", channel=self._channel, receive_own_messages=False, ignore_config=True)
        self._rx = can.Bus(interface="virtual", channel=self._channel, receive_own_messages=False, ignore_config=True)
        self._last_received: int | None = None
        self._frames: list[dict] = []
        self._decoded: dict = {}
        self._pending: deque[tuple[int, can.Message]] = deque()
        self._history: deque[dict] = deque(maxlen=history_limit)
        self._can_history: deque[dict] = deque(maxlen=history_limit * 4)
        self._closed = False
        self._cycle()

    @property
    def timestamp(self) -> str:
        return (SIM_EPOCH + timedelta(seconds=self.tick_count)).isoformat().replace("+00:00", "Z")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        if not self._closed:
            self._tx.shutdown()
            self._rx.shutdown()
            self._closed = True

    def inject_fault(self, name: str, config: dict | None = None):
        self.faults[name] = validate_fault(name, config)
        if name == "battery_overheat":
            self.state.battery_temp_c = float(self.faults[name].get("temperature_c", 88))
        elif name == "sensor_anomaly":
            self.state.current_a = float(self.faults[name].get("current_a", 950))
        elif name == "device_offline":
            self._pending.clear()

    def clear_faults(self):
        if "battery_overheat" in self.faults:
            self.state.battery_temp_c = 31.0
        if "sensor_anomaly" in self.faults:
            self.state.current_a = 12.0
        if "hvac_feedback" in self.faults and self.state.hvac_on:
            self.state.hvac_temp_c = self._hvac_target
        self.faults.clear()
        self._last_bt_timeout = False
        self._pending.clear()

    def reset(self, keep_faults: bool = False):
        faults = deepcopy(self.faults) if keep_faults else {}
        self.state = VehicleState()
        self.tick_count = 0
        self._rng = Random(self.seed)
        self._last_received = None
        self._frames = []
        self._decoded = {}
        self._pending.clear()
        self._history.clear()
        self._can_history.clear()
        self._last_bt_timeout = False
        self._hvac_target = self.state.hvac_temp_c
        self.faults.clear()
        for name, config in faults.items():
            self.inject_fault(name, config)
        self._cycle()

    def set_bluetooth(self, connected: bool) -> None:
        self._last_bt_timeout = bool(connected and "bluetooth_timeout" in self.faults)
        self.state.bluetooth_connected = bool(connected and not self._last_bt_timeout)

    def set_volume(self, volume: int):
        self.state.volume = max(0, min(100, int(volume)))

    def set_hvac(self, on: bool, temperature: float | None = None):
        self.state.hvac_on = bool(on)
        if temperature is not None:
            self._hvac_target = round(max(16, min(30, temperature)) * 2) / 2
            if "hvac_feedback" not in self.faults:
                self.state.hvac_temp_c = self._hvac_target

    def set_door(self, position: str, is_open: bool):
        if position not in DOORS:
            raise ValueError("Unknown virtual door")
        self.state.doors[position] = bool(is_open)
        if is_open:
            self.state.locked = False

    def set_window(self, position: str, percent_open: int):
        if position not in DOORS:
            raise ValueError("Unknown virtual window")
        self.state.windows[position] = max(0, min(100, int(percent_open)))

    def set_locked(self, locked: bool):
        self.state.locked = bool(locked and not any(self.state.doors.values()))

    def set_lights(self, on: bool):
        self.state.lights_on = bool(on)

    def set_seatbelt(self, fastened: bool):
        self.state.seatbelt_fastened = bool(fastened)

    def set_display(self, on: bool):
        self.state.display_on = bool(on)

    def set_seat_heating(self, level: int):
        self.state.seat_heating = max(0, min(3, int(level)))

    def set_soc(self, value: float):
        self.state.soc_pct = max(0.0, min(100.0, value))

    def tick(self, count: int = 1) -> dict:
        if not isinstance(count, int) or not 1 <= count <= 600:
            raise ValueError("count must be an integer between 1 and 600 virtual ticks")
        for _ in range(count):
            self.tick_count += 1
            phase = (self.tick_count - 1) % 40
            old_speed = self.state.speed_kph
            if phase < 15:
                self.state.speed_kph = round(min(72.0, old_speed + 4.8), 1)
            elif phase < 27:
                self.state.speed_kph = 72.0
            else:
                self.state.speed_kph = round(max(0.0, old_speed - 6.0), 1)
            self.state.acceleration_mps2 = round((self.state.speed_kph - old_speed) / 3.6, 1)
            self.state.brake_active = self.state.acceleration_mps2 < 0
            self.state.rpm = round(800 + 34 * self.state.speed_kph)
            consumption = 12 + self.state.speed_kph * 0.6 + max(0.0, self.state.acceleration_mps2) * 22
            if "sensor_anomaly" in self.faults:
                consumption = self.faults["sensor_anomaly"].get("current_a", 950)
            self.state.current_a = round(consumption, 1)
            self.state.soc_pct = round(max(0.0, self.state.soc_pct - 0.02), 2)
            self.state.voltage_v = round(340 + 0.52 * self.state.soc_pct + self._rng.uniform(-0.3, 0.3), 1)
            self.state.battery_temp_c = float(self.faults["battery_overheat"].get("temperature_c", 88)) if "battery_overheat" in self.faults else round(30 + self.state.speed_kph / 25, 1)
            self._cycle()
        return self.snapshot()

    def _messages(self) -> dict:
        s = self.state
        body = {}
        for position, suffix in zip(DOORS, ("FL", "FR", "RL", "RR")):
            body["Door" + suffix] = int(s.doors[position])
            body["Window" + suffix] = int(s.windows[position])
        body.update({"LightsOn": int(s.lights_on), "VehicleLocked": int(s.locked),
                     "SeatbeltFastened": int(s.seatbelt_fastened)})
        return {
            "VirtualPowertrain": {"VehicleSpeed": s.speed_kph, "EngineRPM": s.rpm,
                                  "Acceleration": s.acceleration_mps2, "BrakeActive": int(s.brake_active)},
            "VirtualBattery": {"SOC": s.soc_pct, "Voltage": s.voltage_v, "Current": s.current_a,
                               "Temperature": round(s.battery_temp_c)},
            "VirtualBody": body,
            "VirtualCabin": {"BluetoothConnected": int(s.bluetooth_connected), "HVACOn": int(s.hvac_on),
                             "DisplayOn": int(s.display_on), "Volume": s.volume,
                             "HVACTemperature": s.hvac_temp_c, "SeatHeating": s.seat_heating},
        }

    def _cycle(self):
        if self._closed:
            raise RuntimeError("Simulator closed")
        self._frames = []
        if "device_offline" not in self.faults and "can_drop" not in self.faults:
            delay = self.faults.get("signal_delay", {}).get("ticks", 3) if "signal_delay" in self.faults else 0
            for name, signals in self._messages().items():
                definition = _dbc().get_message_by_name(name)
                payload = definition.encode(signals)
                msg = can.Message(arbitration_id=definition.frame_id, is_extended_id=False, data=payload)
                self._pending.append((self.tick_count + delay, msg))
        else:
            self._pending.clear()
        due = [item for item in self._pending if item[0] <= self.tick_count]
        self._pending = deque(item for item in self._pending if item[0] > self.tick_count)
        for _, msg in due:
            self._tx.send(msg, timeout=0)
        while (received := self._rx.recv(timeout=0)) is not None:
            definition = _dbc().get_message_by_frame_id(received.arbitration_id)
            decoded = definition.decode(received.data, decode_choices=False)
            self._decoded.update(decoded)
            self._last_received = self.tick_count
            record = {
                "timestamp": self.timestamp, "id": f"0x{received.arbitration_id:03X}",
                "data": received.data.hex(" ").upper(), "signal": definition.name,
                "direction": "rx", "signals": decoded,
            }
            self._frames.append(record)
            self._can_history.append(record)
        self._history.append(self.snapshot())

    @property
    def decoded_signals(self) -> dict:
        return dict(self._decoded)

    def alerts(self) -> list[str]:
        s = self.state
        active = []
        if any(s.doors.values()):
            active.append("DOOR_OPEN")
        if not s.seatbelt_fastened:
            active.append("SEATBELT_UNFASTENED")
        if s.soc_pct <= 15:
            active.append("LOW_BATTERY")
        if s.battery_temp_c >= 60:
            active.append("BATTERY_OVERHEAT")
        if abs(s.current_a) >= 300:
            active.append("SENSOR_ANOMALY")
        if self._last_bt_timeout:
            active.append("BLUETOOTH_TIMEOUT")
        if s.hvac_on and s.hvac_temp_c != self._hvac_target:
            active.append("HVAC_MISMATCH")
        if "device_offline" in self.faults:
            active.append("DEVICE_OFFLINE")
        if self._last_received is None or self.tick_count - self._last_received >= 3:
            active.append("CAN_TIMEOUT")
        return active

    def snapshot(self) -> dict:
        return {
            "timestamp": self.timestamp, "device_id": self.device_id, "simulated": True,
            "online": "device_offline" not in self.faults, "virtual_tick": self.tick_count,
            **asdict(self.state), "alerts": self.alerts(), "faults": list(self.faults),
            "can_frames": deepcopy(self._frames),
        }

    def replay(self, *, limit: int | None = None) -> list[dict]:
        history = list(self._history)
        return deepcopy(history if limit is None else history[-max(0, limit):] if limit else [])

    def can_history(self, *, limit: int | None = None) -> list[dict]:
        frames = list(self._can_history)
        return deepcopy(frames if limit is None else frames[-max(0, limit):] if limit else [])
