"""Independent simulated device concurrency; no physical interfaces."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, Lock, current_thread

import can
from can.interfaces import virtual as virtual_bus

from engine import TestEngine
from engine.cases import get_case


BT = "CAB-BT-001"
CAN = "CAN-DBC-001"
TEMP = "BAT-TEMP-001"


def _assertion_plan(*ids):
    return {script: get_case(script).identity()["assertion_revision"] for script in ids}


def _decoded(snapshot, signal):
    return next(frame["signals"][signal] for frame in snapshot["can_frames"] if signal in frame["signals"])


def test_two_devices_execute_overlapping_virtual_cases_with_isolated_faults_and_frames():
    """Synchronize during each first live telemetry event, while both case buses exist.

    If execution were globally serialized, the first callback barrier would time
    out. Separate device faults and actual RX frame content also prove that the
    two virtual channels don't substitute for or interfere with each other.
    """
    telemetry_barrier = Barrier(2, timeout=8)
    snapshots = {"A": [], "B": []}
    planned = [BT, CAN, TEMP]
    pinned = _assertion_plan(*planned)
    workers = []

    def execute(label, faults):
        workers.append(current_thread())
        with TestEngine(seed=42, device_id=f"virtual-{label}") as engine:
            engine.set_faults(faults)

            def listener(event):
                if event["type"] == "telemetry":
                    assert event["run_id"] == f"run-{label}"
                    snapshots[label].append(event["data"])
                    if len(snapshots[label]) == 1:
                        telemetry_barrier.wait()

            return engine.run(planned, run_id=f"run-{label}", on_event=listener, expected_revisions=pinned)

    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="virtual-device-test") as pool:
        first = pool.submit(execute, "A", ["bluetooth_timeout", "battery_overheat"])
        second = pool.submit(execute, "B", [])
        a = first.result(timeout=15)
        b = second.result(timeout=15)

    assert a["callback_errors"] == b["callback_errors"] == []
    assert len({t.ident for t in workers}) == 2
    assert all(not t.is_alive() for t in workers)
    assert [r["status"] for r in a["results"]] == ["failed", "passed", "failed"]
    assert [r["status"] for r in b["results"]] == ["passed", "passed", "passed"]
    assert [r["assertion_revision"] for r in a["results"]] == [r["assertion_revision"] for r in b["results"]]
    assert a["faults"] == ["bluetooth_timeout", "battery_overheat"] and not b["faults"]

    first_a, first_b = snapshots["A"][0], snapshots["B"][0]
    assert first_a["device_id"] == "virtual-A" and first_b["device_id"] == "virtual-B"
    assert first_a["bluetooth_connected"] is False and first_b["bluetooth_connected"] is True
    assert _decoded(first_a, "BluetoothConnected") == 0
    assert _decoded(first_b, "BluetoothConnected") == 1
    assert _decoded(first_a, "Temperature") == 88
    assert _decoded(first_b, "Temperature") == 30
    assert len(first_a["can_frames"]) == len(first_b["can_frames"]) == 4
    assert first_a["speed_kph"] == first_b["speed_kph"] == 4.8
    assert first_a["voltage_v"] == first_b["voltage_v"]
    assert a["results"][1]["actual"] == b["results"][1]["actual"] == {"speed": 9.6, "rpm": 1126}


def test_external_cancel_on_one_active_device_does_not_cancel_other():
    ready_a, ready_b, release = Event(), Event(), Event()
    plan = [BT, CAN, TEMP]
    pinned = _assertion_plan(*plan)
    workers = []

    def execute(engine, label, ready):
        workers.append(current_thread())
        def listener(event):
            if event["type"] == "run.progress" and event["data"].get("case_id") == BT:
                ready.set()
                if not release.wait(8):
                    raise TimeoutError("test coordinator did not release worker")
        return engine.run(plan, run_id=label, on_event=listener, expected_revisions=pinned)

    with TestEngine(device_id="virtual-cancel-a") as a, TestEngine(device_id="virtual-cancel-b") as b:
        with ThreadPoolExecutor(max_workers=2) as pool:
            fa = pool.submit(execute, a, "run-a", ready_a)
            fb = pool.submit(execute, b, "run-b", ready_b)
            try:
                assert ready_a.wait(8) and ready_b.wait(8)
                assert a.status == b.status == "running"
                a.cancel()
            finally:
                release.set()
            ra, rb = fa.result(timeout=15), fb.result(timeout=15)

        assert ra["callback_errors"] == rb["callback_errors"] == []
        assert ra["status"] == "cancelled" and rb["status"] == "passed"
        assert [r["status"] for r in ra["results"]] == ["passed", "cancelled", "cancelled"]
        assert [r["assertion_completed"] for r in ra["results"]] == [True, False, False]
        assert all(r["status"] == "passed" and r["assertion_completed"] for r in rb["results"])
        assert a.run([BT])["status"] == "passed"  # cancellation does not poison a later run
        assert b.status == "passed"

    assert all(not worker.is_alive() for worker in workers)


def test_monitor_fault_changes_do_not_mutate_active_run_or_other_device():
    ready, release = Event(), Event()

    with TestEngine(device_id="virtual-monitor-a") as a, TestEngine(device_id="virtual-monitor-b") as b:
        def listener(event):
            if event["type"] == "run.log" and not ready.is_set():
                ready.set()
                if not release.wait(8):
                    raise TimeoutError("test coordinator did not release worker")

        with ThreadPoolExecutor(max_workers=2) as pool:
            fa = pool.submit(a.run, [BT], on_event=listener)
            try:
                assert ready.wait(8) and a.status == "running"
                a.inject_fault("bluetooth_timeout")
                a.tick()
                b.tick()
                fb = pool.submit(b.run, [BT])
                result_b = fb.result(timeout=8)
                assert result_b["status"] == "passed" and not result_b["faults"]
                assert a.get_faults() == {"bluetooth_timeout": {}}
                assert not b.get_faults()
            finally:
                release.set()
            result_a = fa.result(timeout=10)

        # Active A captured the previously healthy fault configuration.
        assert result_a["callback_errors"] == []
        assert result_a["status"] == "passed" and not result_a["faults"]
        later = a.run([BT])
        assert later["status"] == "failed" and later["faults"] == ["bluetooth_timeout"]


def test_concurrent_virtual_channels_and_worker_threads_are_released(monkeypatch):
    # Track actual Python-CAN virtual channels rather than assuming closure.
    # This inspects the local VirtualBus registry only, never a physical bus.
    created = []
    lock = Lock()
    previous = can.Bus
    reached = Barrier(2, timeout=8)
    workers = []

    def tracked_bus(*args, **kwargs):
        assert kwargs["interface"] == "virtual" and kwargs["ignore_config"] is True
        bus = previous(*args, **kwargs)
        with lock:
            created.append(bus.channel_id)
        return bus

    monkeypatch.setattr(can, "Bus", tracked_bus)

    def execute(label):
        workers.append(current_thread())
        with TestEngine(device_id=label) as engine:
            def listener(event):
                if event["type"] == "telemetry":
                    reached.wait()
                    # Cancel one observed case; its observation is not valid evidence.
                    if label == "cleanup-a":
                        engine.cancel()

            return engine.run([BT], on_event=listener)

    with ThreadPoolExecutor(max_workers=2) as pool:
        fa, fb = pool.submit(execute, "cleanup-a"), pool.submit(execute, "cleanup-b")
        a, b = fa.result(timeout=15), fb.result(timeout=15)

    assert a["callback_errors"] == b["callback_errors"] == []
    assert a["status"] == "cancelled" and b["status"] == "passed"
    assert a["results"][0]["execution_started"] and not a["results"][0]["assertion_completed"]
    # Each device opens a monitor and one isolated case; each opens two buses.
    counts = Counter(created)
    assert len(counts) == 4 and set(counts.values()) == {2}
    with virtual_bus.channels_lock:
        assert not set(counts).intersection(virtual_bus.channels)
    assert len({t.ident for t in workers}) == 2 and all(not t.is_alive() for t in workers)