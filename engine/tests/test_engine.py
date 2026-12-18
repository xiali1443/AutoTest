from concurrent.futures import ThreadPoolExecutor
from threading import Event
import json

import pytest

from engine import TestEngine, VirtualVehicle, list_cases
from engine.report import export_allure


def test_virtual_can_isolated_channels_and_repeatability(vehicle):
    with VirtualVehicle(seed=42, device_id="virtual-test") as other:
        first = vehicle.tick(3)
        second = other.tick(3)
        assert first == second
        vehicle.set_lights(True)
        vehicle.tick()
        assert vehicle.decoded_signals["LightsOn"] == 1
        assert other.tick()["lights_on"] is False
        assert other.decoded_signals["LightsOn"] == 0


def test_virtual_replay_returns_snapshots_not_mutable_references(vehicle):
    vehicle.tick(3)
    history = vehicle.replay(limit=3)
    history[-1]["doors"]["front_left"] = True
    assert vehicle.replay(limit=1)[-1]["doors"]["front_left"] is False
    assert vehicle.replay(limit=0) == []
    assert len(vehicle.can_history(limit=3)) == 3


def test_engine_baseline_runs_real_registered_cases(engine):
    all_ids = [case["id"] for case in list_cases()]
    report = engine.run(all_ids, run_id="baseline")
    assert report["total"] == 41
    assert report["passed"] == 41
    assert report["failed"] == 0
    assert report["status"] == "passed"
    assert [r["case_id"] for r in report["results"]] == all_ids
    assert all(r["expected"] == r["actual"] for r in report["results"])
    assert report["progress"] == 100


@pytest.mark.parametrize("fault,baseline_case,detector_case", [
    ("bluetooth_timeout", "CAB-BT-001", "CAB-BT-004"),
    ("hvac_feedback", "CAB-HVAC-001", "CAB-HVAC-004"),
    ("battery_overheat", "BAT-TEMP-001", "BAT-TEMP-002"),
    ("can_drop", "CAN-TIME-001", "CAN-TIME-002"),
    ("sensor_anomaly", "BAT-SENSOR-001", "BAT-SENSOR-002"),
    ("device_offline", "SYS-OFF-001", "SYS-OFF-002"),
    ("signal_delay", "CAN-DBC-001", "CAN-DELAY-001"),
])
def test_fault_detected_vs_assertion_failed_then_recover(engine, fault, baseline_case, detector_case):
    engine.inject_fault(fault)
    report = engine.run([baseline_case, detector_case])
    assert report["status"] == "failed"
    assert [r["status"] for r in report["results"]] == ["failed", "passed"]
    assert report["results"][0]["expected"] != report["results"][0]["actual"]
    engine.clear_faults()
    recovered = engine.run([baseline_case])
    assert recovered["status"] == "passed"
    assert recovered["faults"] == []


def test_fault_config_validation_is_atomic(engine):
    engine.inject_fault("battery_overheat", {"temperature_c": 91})
    assert engine.get_vehicle_state()["battery_temp_c"] == 91
    with pytest.raises(ValueError):
        engine.set_faults({"can_drop": {}, "signal_delay": {"ticks": 200}})
    assert engine.get_vehicle_state()["faults"] == ["battery_overheat"]
    for name, conf in (("custom_command", {}), ("can_drop", {"channel": "can0"}), ("battery_overheat", {"temperature_c": float("nan")})):
        with pytest.raises(ValueError):
            engine.inject_fault(name, conf)


def test_case_validation_not_arbitrary_execution(engine):
    with pytest.raises(ValueError, match="Unknown registered case"):
        engine.run(["__import__('os').system('anything')"])
    with pytest.raises(ValueError):
        engine.run([])
    assert engine.latest_run is None


def test_event_progress_and_log_payload(engine):
    events = []
    report = engine.run(["CAB-BT-001", "BODY-DOOR-001"], run_id="run1", on_event=events.append)
    assert report["status"] == "passed"
    assert {e["type"] for e in events} == {"run.progress", "telemetry", "run.log"}
    assert all(e["run_id"] == "run1" and "timestamp" in e for e in events)
    progress = [e["data"]["progress"] for e in events if e["type"] == "run.progress"]
    assert progress == [50, 100, 100]
    assert [e for e in events if e["type"] == "telemetry"][1]["data"]["alerts"] == ["DOOR_OPEN"]


def test_callback_failure_not_fabricated_assertion_failure(engine):
    def bad_listener(_):
        raise RuntimeError("listener closed")
    report = engine.run(["CAB-BT-001"], on_event=bad_listener)
    assert report["status"] == "passed"
    assert report["callback_errors"]


def test_cooperative_cancel_and_busy_lock(engine):
    running = Event()
    def listener(event):
        if event["type"] == "run.log":
            running.set()
    with ThreadPoolExecutor(max_workers=1) as pool:
        job = pool.submit(engine.run, ["CAB-BT-001", "CAB-BT-002"], on_event=listener, case_delay_s=1)
        assert running.wait(2)
        with pytest.raises(RuntimeError, match="active run"):
            engine.run(["CAB-BT-001"])
        engine.cancel()
        report = job.result(timeout=3)
    assert report["status"] == "cancelled"
    assert report["cancelled"] == 2
    assert all(r["actual"] is None for r in report["results"])
    assert engine.run(["CAB-BT-001"])["status"] == "passed"


def test_cooperative_timeout(engine):
    report = engine.run(["CAB-BT-001", "CAB-BT-002"], case_delay_s=0.1, timeout_s=0.01)
    assert report["status"] == "error"
    assert report["errors"] == 2
    assert all(r["error_message"] for r in report["results"])


def test_report_and_allure_evidence(engine, tmp_path):
    engine.inject_fault("bluetooth_timeout")
    report = engine.run(["CAB-BT-001", "CAB-BT-004"])
    dest = engine.export_report(tmp_path / "report.json")
    assert json.loads(dest.read_text()) == report
    assert export_allure(report, tmp_path / "allure") == 2
    records = [json.loads(path.read_text()) for path in (tmp_path / "allure").glob("*-result.json")]
    assert {x["status"] for x in records} == {"passed", "failed"}
    for result in records:
        attachment = result["attachments"][0]["source"]
        evidence = json.loads((tmp_path / "allure" / attachment).read_text())
        assert "expected" in evidence and "actual" in evidence and "logs" in evidence


def test_case_faults_are_isolated_from_subsequent_cases_and_live_state(engine):
    report = engine.run(["CAB-BT-004", "CAB-BT-001"])
    assert report["passed"] == 2
    assert engine.get_vehicle_state()["faults"] == []


def test_run_query_and_async_bridge(engine):
    import asyncio
    report = asyncio.run(engine.run_async(["CAB-BT-001"], run_id="query-id"))
    assert report == engine.get_run("query-id")
    assert len(engine.get_results("query-id")) == 1
    assert engine.get_logs("query-id")
    assert engine.get_run("missing") is None
    assert engine.get_results("missing") == []


def test_async_cancel_does_not_leave_worker_running(engine):
    import asyncio
    async def scenario():
        running = Event()
        def listener(event):
            if event["type"] == "run.log":
                running.set()
        task = asyncio.create_task(engine.run_async(["CAB-BT-001", "CAB-BT-002"], on_event=listener, case_delay_s=0.5))
        assert await asyncio.to_thread(running.wait, 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert engine.status == "cancelled"
        assert engine.latest_run["cancelled"] == 2
    asyncio.run(scenario())
