"""Thread-safe task lifecycle, registered assertions, and event/report contract."""
from __future__ import annotations

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from threading import Event, Lock, RLock
from time import monotonic
from typing import Callable
from uuid import uuid4

from .cases import get_case, list_cases
from .identity import ENGINE_SEMANTICS_VERSION
from .simulator import FAULTS, VirtualVehicle, validate_fault


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class TestEngine:
    """A local simulation worker with a thread-safe live monitor and cancellation.

    Every registered case executes with an isolated VirtualVehicle seeded from
    the configured seed and a snapshot of active faults. During a run,
    configuration edits affect only the monitor and subsequent runs.
    """

    __test__ = False  # Pytest should not collect this class as test code.

    def __init__(self, seed: int = 42, device_id: str = "virtual-001"):
        self.seed = seed
        self.device_id = device_id
        self._lock = RLock()
        self._run_lock = Lock()
        self._cancel = Event()
        self._monitor = VirtualVehicle(seed, device_id)
        self._latest_run: dict | None = None
        self._status = "idle"
        self._closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.cancel()
        # Let the runner complete its own isolated simulator cleanup.
        with self._lock:
            if not self._closed:
                self._cancel.set()
                self._monitor.close()
                self._closed = True

    @staticmethod
    def list_cases() -> list[dict]:
        return list_cases()

    @staticmethod
    def list_faults() -> list[dict]:
        return [{"id": key, "description": value} for key, value in FAULTS.items()]

    def _assert_open(self):
        if self._closed:
            raise RuntimeError("TestEngine is closed")

    def inject_fault(self, name: str, config: dict | None = None):
        with self._lock:
            self._assert_open()
            self._monitor.inject_fault(name, config)
            return list(self._monitor.faults)

    def set_faults(self, faults: list[str] | dict[str, dict]):
        if not isinstance(faults, (list, dict)):
            raise ValueError("Expected fault name list or configuration object")
        mapping = {name: {} for name in faults} if isinstance(faults, list) else faults
        checked = {name: validate_fault(name, config) for name, config in mapping.items()}
        with self._lock:
            self._assert_open()
            self._monitor.clear_faults()
            for name, config in checked.items():
                self._monitor.inject_fault(name, config)
            return list(checked)

    def clear_faults(self):
        return self.set_faults([])

    def get_faults(self) -> dict:
        with self._lock:
            self._assert_open()
            return deepcopy(self._monitor.faults)

    def reset(self):
        with self._lock:
            self._assert_open()
            self._monitor.reset()

    def get_vehicle_state(self, *, advance: bool = True) -> dict:
        with self._lock:
            self._assert_open()
            return self._monitor.tick() if advance else self._monitor.snapshot()

    def tick(self, count: int = 1) -> dict:
        with self._lock:
            self._assert_open()
            return self._monitor.tick(count)

    def get_history(self, *, limit: int | None = None) -> list[dict]:
        with self._lock:
            self._assert_open()
            return self._monitor.replay(limit=limit)

    def get_can_history(self, *, limit: int | None = None) -> list[dict]:
        with self._lock:
            self._assert_open()
            return self._monitor.can_history(limit=limit)

    @property
    def status(self) -> str:
        with self._lock:
            return self._status

    @property
    def latest_run(self) -> dict | None:
        with self._lock:
            return deepcopy(self._latest_run)

    def get_status(self) -> dict:
        with self._lock:
            return {"status": self._status, "run": deepcopy(self._latest_run)}

    def get_run(self, run_id: str | None = None) -> dict | None:
        summary = self.latest_run
        if summary is not None and (run_id is None or run_id == summary["run_id"]):
            return summary
        return None

    def get_results(self, run_id: str | None = None) -> list[dict]:
        summary = self.get_run(run_id)
        return summary["results"] if summary else []

    def get_logs(self, run_id: str | None = None) -> list[dict]:
        return [{"case_id": result["case_id"], "message": line}
                for result in self.get_results(run_id) for line in result["logs"]]

    def cancel(self):
        self._cancel.set()

    async def run_async(self, case_ids, run_id=None, on_event=None, **kwargs):
        """Bridge to asyncio without blocking the event loop; cancel cooperatively."""
        cancelled = Event()
        started = Event()

        def listener(event):
            started.set()  # Only set after this particular run acquired its lock.
            if cancelled.is_set():
                self.cancel()
            if on_event is not None:
                on_event(event)

        task = asyncio.create_task(asyncio.to_thread(self.run, case_ids, run_id, listener, **kwargs))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            # If cancellation precedes the worker's first event, listener()
            # still sees it and cancels before a case begins.
            cancelled.set()
            if started.is_set():
                self.cancel()
            try:
                await task
            except (RuntimeError, ValueError):
                pass
            raise

    def run(
        self,
        case_ids: list[str],
        run_id: str | None = None,
        on_event: Callable[[dict], None] | None = None,
        *,
        case_delay_s: float = 0.0,
        timeout_s: float | None = None,
        case_timeout_s: float = 10.0,
        expected_revisions: dict[str, str] | None = None,
    ) -> dict:
        if not isinstance(case_ids, (list, tuple)) or not case_ids:
            raise ValueError("At least one registered case ID is required")
        if len(case_ids) > 1000:
            raise ValueError("Maximum 1000 registered cases per run")
        cases = [get_case(case_id) for case_id in case_ids]
        identities = [case.identity() for case in cases]
        if expected_revisions is not None:
            # A pinned job must never silently execute a newer definition.
            if not isinstance(expected_revisions, dict) or set(expected_revisions) != set(case_ids):
                raise ValueError("Expected revisions must cover exactly the selected registered IDs")
            for case, identity in zip(cases, identities):
                if expected_revisions[case.id] != identity["assertion_revision"]:
                    raise ValueError(f"Assertion revision changed for {case.id}; create a new versioned run")
        if not 0 <= case_delay_s <= 60:
            raise ValueError("case_delay_s must be between 0 and 60")
        if not 0 < case_timeout_s <= 300:
            raise ValueError("case_timeout_s must be between 0 and 300")
        if timeout_s is not None and not 0 < timeout_s <= 3600:
            raise ValueError("timeout_s must be between 0 and 3600")
        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("This engine already has an active run")
        try:
            with self._lock:
                self._assert_open()
                configured_faults = deepcopy(self._monitor.faults)
                self._cancel.clear()
                self._status = "running"
                summary = {
                    "run_id": run_id or f"run-{uuid4().hex[:12]}",
                    "status": "running", "started_at": utc_now(), "finished_at": None,
                    "device_id": self.device_id, "simulated": True, "seed": self.seed,
                    "faults": list(configured_faults), "fault_config": configured_faults,
                    "engine_semantics_version": ENGINE_SEMANTICS_VERSION,
                    "planned_assertions": deepcopy(identities),
                    "total": len(cases), "passed": 0, "failed": 0,
                    "cancelled": 0, "errors": 0, "progress": 0, "results": [],
                    "callback_errors": [],
                }
                self._latest_run = deepcopy(summary)
            start = monotonic()
            run_deadline = None if timeout_s is None else start + timeout_s

            def emit(event_type: str, data: dict):
                if on_event is not None:
                    try:
                        on_event({"type": event_type, "run_id": summary["run_id"],
                                  "timestamp": utc_now(), "data": deepcopy(data)})
                    except Exception as exc:
                        # Listener failure must not abort the test or falsify its result.
                        summary["callback_errors"].append(f"{type(exc).__name__}: {exc}")

            for case, identity in zip(cases, identities):
                case_start = monotonic()
                case_started_at = utc_now()
                logs = [f"准备注册用例 {case.id}: {case.name}"]
                event_log = lambda message: emit("run.log", {"message": message, "case_id": case.id, "level": "info"})
                event_log(logs[0])
                actual = None
                execution_started = False
                error = None
                status = "passed"
                if self._cancel.is_set():
                    status, error = "cancelled", "任务已取消，未执行此用例"
                elif run_deadline is not None and monotonic() >= run_deadline:
                    status, error = "error", "任务执行超时，未执行此用例"
                else:
                    # Delay is interruptible wall time for interactive demos; the
                    # case itself is bounded, registered, nonblocking virtual logic.
                    wait_budget = min(case_delay_s, case_timeout_s)
                    if run_deadline is not None:
                        wait_budget = min(wait_budget, max(0, run_deadline - monotonic()))
                    if wait_budget:
                        self._cancel.wait(wait_budget)
                    if self._cancel.is_set():
                        status, error = "cancelled", "任务在用例执行前取消"
                    elif monotonic() - case_start >= case_timeout_s or (run_deadline is not None and monotonic() >= run_deadline):
                        status, error = "error", "执行超时"
                    else:
                        try:
                            with VirtualVehicle(self.seed, self.device_id) as vehicle:
                                for fault, cfg in configured_faults.items():
                                    vehicle.inject_fault(fault, cfg)
                                execution_started = True
                                logs.append(f"执行注册用例 {case.id}")
                                logs.extend(case.steps)
                                actual = case.observe(vehicle)
                                status = "passed" if actual == case.expected else "failed"
                                if status == "failed":
                                    error = "实际观察值与注册断言预期不一致"
                                emit("telemetry", vehicle.snapshot())
                        except Exception as exc:
                            status, error = "error", f"{type(exc).__name__}: {exc}"
                        if monotonic() - case_start > case_timeout_s or (run_deadline is not None and monotonic() >= run_deadline):
                            status, error = "error", "执行超时"
                        elif self._cancel.is_set():
                            status, error = "cancelled", "任务执行期间取消"
                if execution_started:
                    logs.append(f"观察值: {json.dumps(actual, ensure_ascii=False, sort_keys=True)}")
                else:
                    logs.append("未启动实际观察步骤")
                if status not in ("passed", "failed"):
                    logs.append("没有有效的断言结果；不得计为功能失败或通过")
                logs.append(f"判定: {status}" + (f" ({error})" if error else ""))
                result = {
                    "run_id": summary["run_id"], "case_id": case.id, "case_name": case.name,
                    "module": case.module, "status": status, "expected": deepcopy(case.expected),
                    **identity,
                    "execution_started": execution_started,
                    "assertion_completed": status in ("passed", "failed"),
                    "outcome_kind": (
                        "assertion" if status in ("passed", "failed") else
                        "cancelled" if status == "cancelled" else "infrastructure_error"
                    ),
                    "actual": actual, "error_message": error,
                    "duration_ms": round((monotonic() - case_start) * 1000),
                    "started_at": case_started_at, "finished_at": utc_now(), "logs": logs,
                }
                summary["results"].append(result)
                summary["errors" if status == "error" else status] += 1
                summary["progress"] = round(len(summary["results"]) / summary["total"] * 100)
                with self._lock:
                    self._latest_run = deepcopy(summary)
                for line in logs[1:]:
                    event_log(line)
                emit("run.progress", {
                    k: summary[k] for k in ("run_id", "status", "progress", "total", "passed", "failed", "cancelled", "errors")
                } | {"completed": len(summary["results"]), "case_id": case.id, "case_status": status})
            summary["status"] = (
                "error" if summary["errors"] else "cancelled" if summary["cancelled"]
                else "failed" if summary["failed"] else "passed"
            )
            summary["finished_at"] = utc_now()
            summary["duration_ms"] = round((monotonic() - start) * 1000)
            with self._lock:
                self._status = summary["status"]
                self._latest_run = deepcopy(summary)
            emit("run.progress", {
                k: summary[k] for k in ("run_id", "status", "progress", "total", "passed", "failed", "cancelled", "errors")
            })
            with self._lock:
                self._latest_run = deepcopy(summary)
            return deepcopy(summary)
        finally:
            with self._lock:
                if self._status == "running":
                    self._status = "error"
                    if self._latest_run:
                        self._latest_run["status"] = "error"
                        self._latest_run["finished_at"] = utc_now()
            self._run_lock.release()

    def export_report(self, path: str | Path, summary: dict | None = None) -> Path:
        report = summary if summary is not None else self.latest_run
        if not report:
            raise ValueError("No completed or active run to export")
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return output
