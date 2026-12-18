"""Export standard Allure 2 result records without running external commands."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4


def _ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def export_allure(summary: dict, directory: str | Path) -> int:
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=True)
    for case in summary["results"]:
        uid = str(uuid4())
        stable = hashlib.sha256(case["case_id"].encode()).hexdigest()
        evidence_source = uid + "-attachment.json"
        evidence = {
            "expected": case["expected"], "actual": case["actual"], "logs": case["logs"],
            "script_ref": case.get("script_ref", case["case_id"]),
            "assertion_revision": case.get("assertion_revision"),
            "assertion_version": case.get("assertion_version"),
            "assertion_completed": case.get("assertion_completed", case["status"] in ("passed", "failed")),
            "outcome_kind": case.get("outcome_kind"),
        }
        (output / evidence_source).write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        result = {
            "uuid": uid, "historyId": case.get("assertion_revision") or stable, "testCaseId": stable, "fullName": case["case_id"],
            "name": case["case_name"], "status": {"cancelled": "skipped", "error": "broken"}.get(case["status"], case["status"]),
            "statusDetails": {"message": case["error_message"] or ""},
            "stage": "finished", "start": _ms(case["started_at"]), "stop": _ms(case["finished_at"]),
            "labels": [{"name": "suite", "value": case["module"]}, {"name": "framework", "value": "AutoTest"},
                       {"name": "language", "value": "python"}, {"name": "tag", "value": "simulation"}],
            "parameters": [
                {"name": "faults", "value": ", ".join(summary["faults"]) or "none"},
                {"name": "assertion_revision", "value": case.get("assertion_revision") or "unknown"},
            ],
            "attachments": [{"name": "Assertion evidence", "source": evidence_source, "type": "application/json"}],
        }
        (output / f"{uid}-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(summary["results"])
