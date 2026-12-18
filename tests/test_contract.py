"""Public contract tests for the live engine/backend boundary, no mocked successes."""
from __future__ import annotations
from datetime import datetime
import json
import unittest

from engine import list_cases, TestEngine

REQUIRED_CASE_FIELDS = {"id", "name", "module", "script_ref"}
REQUIRED_RESULT_FIELDS = {
    "run_id", "case_id", "case_name", "module", "status", "expected", "actual",
    "error_message", "duration_ms", "started_at", "finished_at", "logs",
}
REQUIRED_TELEMETRY_FIELDS = {
    "timestamp", "speed_kph", "rpm", "soc_pct", "voltage_v", "current_a",
    "battery_temp_c", "doors", "bluetooth_connected", "volume", "hvac_on",
    "hvac_temp_c", "alerts", "can_frames",
}


class BoundaryContractTest(unittest.TestCase):
    def test_registered_catalog_unique_and_serializable(self):
        catalog = list_cases()
        self.assertGreaterEqual(len(catalog), 30)
        ids = []
        for row in catalog:
            self.assertTrue(REQUIRED_CASE_FIELDS.issubset(row), row)
            ids.append(row["id"])
            self.assertIsInstance(row["id"], str)
        self.assertEqual(len(ids), len(set(ids)))
        json.dumps(catalog)

    def test_run_result_can_pass_through_backend_json(self):
        catalog = list_cases()
        selected = [row["id"] for row in catalog[:3]]
        with TestEngine(seed=42) as engine:
            report = engine.run(selected, run_id="contract-test")
        self.assertEqual(report["run_id"], "contract-test")
        self.assertEqual(len(report["results"]), len(selected))
        for row in report["results"]:
            self.assertTrue(REQUIRED_RESULT_FIELDS.issubset(row), row)
            self.assertIn(row["case_id"], selected)
            self.assertEqual(row["run_id"], "contract-test")
            self.assertIn(row["status"], {"passed", "failed", "cancelled", "error"})
            self.assertGreaterEqual(row["duration_ms"], 0)
            for key in ("started_at", "finished_at"):
                self.assertIsNotNone(datetime.fromisoformat(row[key].replace("Z", "+00:00")).tzinfo)
        json.dumps(report)

    def test_readable_telemetry(self):
        with TestEngine(seed=42) as engine:
            telemetry = engine.get_vehicle_state()
        self.assertTrue(REQUIRED_TELEMETRY_FIELDS.issubset(telemetry), telemetry.keys())
        self.assertGreaterEqual(telemetry["soc_pct"], 0)
        self.assertLessEqual(telemetry["soc_pct"], 100)
        self.assertIsInstance(telemetry["doors"], dict)
        self.assertIsInstance(telemetry["can_frames"], list)
        json.dumps(telemetry)


if __name__ == "__main__":
    unittest.main()
