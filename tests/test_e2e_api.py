"""E2E demo smoke test exercising uvicorn, DB, API auth and real engine.

Run from repo root: .venv/bin/python -m unittest discover -s tests -v
Creates a disposable SQLite DB and temporary port; never edits demo DB.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from urllib.error import HTTPError
from urllib.request import Request
from urllib.parse import quote
from websockets.sync.client import connect
from loopback_process import free_port, start_api, wait_ready, stop_process, cleanup_temp, OPENER

ROOT = Path(__file__).resolve().parents[1]
TERMINAL = {"passed", "failed", "cancelled", "error"}


def items(payload):
    if isinstance(payload, list):
        return payload
    return payload["items"]


class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.TemporaryDirectory(prefix="autotest-e2e-")
        cls.addClassCleanup(cleanup_temp, cls.work)
        cls.tmp = Path(cls.work.name)
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}/api/v1"
        cls.db = cls.tmp / "smoke.sqlite3"
        cls.stop_file = cls.tmp / "stop.flag"
        cls.log = cls.tmp / "server.log"
        cls.process = None
        cls.env = {**os.environ, "AUTOTEST_DEMO": "1", "ENGINE_MODE": "real",
                   "QUEUE_MODE": "local", "CASE_DELAY_S": "0.01",
                   "DATABASE_URL": f"sqlite:///{cls.db}",
                   "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"), str(ROOT)]),
                   "JWT_SECRET": "autotest-e2e-secret-not-for-production"}
        cls.token = None
        cls.addClassCleanup(cls.stop_server)
        cls.start_server()

    @classmethod
    def start_server(cls):
        cls.process = start_api(sys.executable, cls.port, cls.env, cls.log, cls.stop_file)
        try:
            wait_ready(cls.base + "/health", cls.process, cls.log)
        except BaseException:
            cls.stop_server()
            raise

    @classmethod
    def stop_server(cls):
        if cls.process is not None:
            stop_process(cls.process, port=cls.port, stop_file=cls.stop_file)
            cls.process = None

    def request(self, path, method="GET", body=None, allowed=(200,), auth=True, raw=False):
        headers = {"Content-Type": "application/json"}
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                      method=method, headers=headers)
        try:
            with OPENER.open(req, timeout=10) as response:
                code, contents = response.status, response.read()
        except HTTPError as exc:
            code, contents = exc.code, exc.read()
        self.assertIn(code, allowed, f"{method} {path}: {code} {contents[:1000]!r}")
        if raw or not contents:
            return contents
        return json.loads(contents.decode())

    def login(self):
        login = self.request("/auth/login", "POST", {"username":"admin","password":"admin123"}, auth=False)
        self.assertTrue(login["access_token"])
        self.token = login["access_token"]
        self.assertEqual(self.request("/auth/me")["username"], "admin")

    def create_run(self, case_id, device_id, faults, label):
        response = self.request("/runs", "POST", {"case_ids":[case_id], "device_id":device_id,
            "name":label, "faults":faults}, allowed=(200,201,202))
        return response["id"]

    def await_run(self, run_id):
        for _ in range(160):
            payload = self.request("/runs/" + run_id)
            if payload["status"] in TERMINAL:
                return payload
            time.sleep(.15)
        self.fail(f"run {run_id} did not reach terminal state")

    def test_real_engine_fault_defect_recovery_and_persistence(self):
        self.request("/auth/me", allowed=(401,403), auth=False)
        self.login()
        catalog = items(self.request("/cases?page=1&page_size=100"))
        self.assertGreaterEqual(len(catalog), 30)
        device = next(device for device in items(self.request("/devices")) if device["status"] == "online")
        # Locate ordinary connection case, not a fault-detection-specific test.
        matches = [c for c in catalog if c.get("script_ref") == "CAB-BT-001"]
        self.assertTrue(matches, "missing ordinary registered Bluetooth connection case")
        case = matches[0]
        new_case = self.request("/cases", "POST", {
            "name":"E2E Bluetooth verification",
            "module":case["module"], "priority":"high", "script_ref":case["script_ref"],
            "preconditions":"Virtual online", "steps":["Connect"], "expected":"Connected",
            "description":"Integration test fixture"
        }, allowed=(200,201))
        self.assertTrue(new_case.get("id"))
        self.request("/cases", "POST", {
            "name":"Invalid script", "module":case["module"], "priority":"high", "script_ref":"not-a-registered-script",
            "preconditions":"", "steps":["Invalid"], "expected":"", "description":""
        }, allowed=(400,404,409,422))
        normal_id = self.create_run(new_case["id"], device["id"], [], "Normal")
        normal = self.await_run(normal_id)
        self.assertEqual(normal["status"], "passed", normal)
        normal_results = items(self.request(f"/runs/{normal_id}/results"))
        self.assertTrue(normal_results)
        self.assertEqual(normal_results[0]["status"], "passed")
        telemetry = self.request("/telemetry")
        self.assertTrue(telemetry["simulated"])
        self.assertIn("speed_kph", telemetry)
        failed_id = self.create_run(new_case["id"], device["id"], ["bluetooth_timeout"], "Injected fault")
        failed = self.await_run(failed_id)
        self.assertEqual(failed["status"], "failed", failed)
        failed_results = items(self.request(f"/runs/{failed_id}/results"))
        first = failed_results[0]
        self.assertEqual(first["status"], "failed")
        self.assertNotEqual(first["expected"], first["actual"])
        defect = self.request("/defects", "POST", {
            "title":"Bluetooth timeout reproduced", "severity":"high", "status":"open",
            "assignee":"tester", "run_id":failed_id, "case_id":first["case_id"], "description":"E2E fixture"
        }, allowed=(200,201))
        self.assertTrue(defect.get("id"))
        self.request("/faults", "POST", {"faults":[]}, allowed=(200,201,204))
        recovery_id = self.request(f"/runs/{failed_id}/retry", "POST", allowed=(200,201,202))["id"]
        self.assertEqual(self.await_run(recovery_id)["status"], "passed")
        self.request(f"/defects/{defect['id']}", "PATCH", {"status":"resolved","retest_run_ids":[recovery_id]}, allowed=(200,204))
        report = self.request(f"/runs/{failed_id}/report", raw=True)
        self.assertGreater(len(report), 50)
        logs = items(self.request(f"/runs/{failed_id}/logs"))
        self.assertTrue(logs)
        export = self.request(f"/runs/{failed_id}/report?format=json")
        self.assertTrue(export["simulated"])
        self.assertEqual(export["results"][0]["status"], "failed")
        history = items(self.request("/telemetry/history"))
        self.assertTrue(history)
        dashboard = self.request("/dashboard")
        self.assertEqual(dashboard["total_runs"], 3)
        self.assertAlmostEqual(dashboard["pass_rate"], 66.67, places=2)
        with connect(f"ws://127.0.0.1:{self.port}/api/v1/ws?token={quote(self.token)}", open_timeout=5, proxy=None) as ws:
            kinds = set()
            until = time.monotonic() + 5
            while time.monotonic() < until and not {"telemetry", "run.progress"}.issubset(kinds):
                event = json.loads(ws.recv(timeout=4))
                self.assertIn("timestamp", event)
                self.assertIn("data", event)
                kinds.add(event["type"])
            self.assertTrue({"telemetry", "run.progress"}.issubset(kinds), kinds)
        # actual DB durability: restart uvicorn with same DB file and reload
        self.stop_server()
        self.start_server()
        self.login()
        self.assertEqual(self.request(f"/runs/{normal_id}")["status"], "passed")
        self.assertEqual(self.request(f"/runs/{failed_id}")["status"], "failed")
        defects = items(self.request("/defects"))
        self.assertTrue(any(d["id"] == defect["id"] and d["status"] == "resolved" for d in defects))


if __name__ == "__main__":
    unittest.main()
