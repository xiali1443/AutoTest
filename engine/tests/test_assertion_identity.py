"""Versioned evidence identity, distinct execution outcomes, and pinned retries."""
from dataclasses import replace
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest

from engine import TestEngine, list_cases
from engine.cases import get_case
from engine.identity import assertion_revision
import engine.runner as runner

BT = "CAB-BT-001"
DETECT = "CAB-BT-004"
VOL = "CAB-VOL-001"


def different_observation(vehicle):
    # A named alternate function, so its altered source semantics are hashable.
    return vehicle.state.volume


def test_all_registered_identities_unique_and_stable_across_fresh_process():
    catalog = list_cases()
    revisions = {entry["script_ref"]: entry["assertion_revision"] for entry in catalog}
    assert len(revisions) == 41
    assert len(set(revisions.values())) == len(revisions)
    assert all(re.fullmatch(r"[0-9a-f]{64}", rev) for rev in revisions.values())
    assert all(c["assertion_revision"] == c["assertion_fingerprint"] for c in catalog)
    assert all(c["assertion_version"] and c["engine_semantics_version"] for c in catalog)
    repo = Path(__file__).resolve().parents[2]
    code = (
        "from engine import list_cases;"
        "import json;"
        "print(json.dumps({x['script_ref']:x['assertion_revision'] for x in list_cases()}))"
    )
    fresh = subprocess.check_output(
        [sys.executable, "-c", code], cwd=repo, env={**os.environ, "PYTHONHASHSEED": "113"},
        text=True, timeout=20,
    )
    assert json.loads(fresh) == revisions


def test_identity_changes_for_executable_semantics_not_display_labels():
    case = get_case(BT)
    original = case.identity()["assertion_revision"]
    revised_labels = replace(case, name="New display label", priority="low", steps=("Display only",))
    assert revised_labels.identity()["assertion_revision"] == original
    assert replace(case, expected=False).identity()["assertion_revision"] != original
    # Even if Python's equality allows True == 1, the canonical expected type matters.
    assert replace(case, expected=1).identity()["assertion_revision"] != original
    assert replace(case, observe=different_observation).identity()["assertion_revision"] != original
    assert replace(case, assertion_version="2").identity()["assertion_revision"] != original
    assert assertion_revision(case.id, case.assertion_version, case.expected, case.observe,
                              engine_semantics_version="2") != original
    assert assertion_revision(case.id, case.assertion_version, case.expected, case.observe,
                              evaluator_version="2") != original
    assert get_case(VOL).identity()["assertion_revision"] != original


def test_expected_revisions_validate_entire_plan_before_execution(engine):
    meta = get_case(BT).identity()
    revision = meta["assertion_revision"]
    events = []
    for invalid in ({BT: "0" * 64}, {}, {BT: revision, VOL: revision}):
        with pytest.raises(ValueError, match="revision|revisions"):
            engine.run([BT], on_event=events.append, expected_revisions=invalid)
        assert events == []
        assert engine.latest_run is None
    pinned = engine.run([BT], expected_revisions={BT: revision})
    assert pinned["results"][0]["assertion_revision"] == revision
    assert pinned["planned_assertions"] == [meta]


def test_fault_detection_and_actual_same_script_recovery_are_comparable(engine):
    identity = get_case(BT).identity()
    revision = identity["assertion_revision"]
    engine.inject_fault("bluetooth_timeout")
    failed = engine.run(
        [BT, DETECT],
        expected_revisions={BT: revision, DETECT: get_case(DETECT).identity()["assertion_revision"]},
    )
    functional, detector = failed["results"]
    assert (functional["status"], functional["expected"], functional["actual"]) == ("failed", True, False)
    assert detector["status"] == "passed" and detector["assertion_completed"] is True
    assert functional["assertion_completed"] is True and functional["outcome_kind"] == "assertion"
    assert functional["assertion_revision"] != detector["assertion_revision"]
    engine.clear_faults()
    recovered = engine.run([BT], expected_revisions={BT: revision})
    result = recovered["results"][0]
    assert (result["status"], result["expected"], result["actual"]) == ("passed", True, True)
    assert result["assertion_revision"] == functional["assertion_revision"]
    assert failed["fault_config"] != recovered["fault_config"]
    assert result["assertion_completed"] is True


def test_seed_device_and_execution_conditions_do_not_change_assertion_identity():
    expected = get_case(BT).identity()["assertion_revision"]
    with TestEngine(seed=11, device_id="sample-a") as first, TestEngine(seed=85, device_id="sample-b") as second:
        first.inject_fault("bluetooth_timeout")
        fail = first.run([BT])["results"][0]
        passed = second.run([BT])["results"][0]
        assert {fail["status"], passed["status"]} == {"passed", "failed"}
        assert fail["assertion_revision"] == passed["assertion_revision"] == expected


def test_cancel_after_one_completed_assertion_then_retry_is_not_prior_failure(engine):
    plan = [BT, VOL, DETECT]
    pinned = {case_id: get_case(case_id).identity()["assertion_revision"] for case_id in plan}

    def cancel_after_first(event):
        if event["type"] == "run.progress" and event["data"].get("case_id") == BT:
            engine.cancel()

    before = engine.run(plan, on_event=cancel_after_first, expected_revisions=pinned)
    assert [r["status"] for r in before["results"]] == ["passed", "cancelled", "cancelled"]
    assert [r["assertion_completed"] for r in before["results"]] == [True, False, False]
    assert [r["execution_started"] for r in before["results"]] == [True, False, False]
    assert all(r["actual"] is None for r in before["results"][1:])
    assert all(r["outcome_kind"] == "cancelled" for r in before["results"][1:])
    after = engine.run(plan, expected_revisions=pinned)
    assert after["passed"] == 3
    assert [r["assertion_revision"] for r in before["results"]] == [r["assertion_revision"] for r in after["results"]]
    assert not [a for a, b in zip(before["results"], after["results"])
                if a["status"] == "failed" and a["assertion_completed"] and b["status"] == "passed"]


def test_infrastructure_error_then_retry_is_not_prior_assertion_failure(engine, monkeypatch):
    rev = get_case(BT).identity()["assertion_revision"]

    def failed_fixture(*args, **kwargs):
        raise RuntimeError("test-only virtual fixture startup failure")

    with monkeypatch.context() as patch:
        patch.setattr(runner, "VirtualVehicle", failed_fixture)
        first = engine.run([BT], expected_revisions={BT: rev})["results"][0]
    assert first["status"] == "error"
    assert first["outcome_kind"] == "infrastructure_error"
    assert first["assertion_completed"] is False
    assert first["execution_started"] is False
    assert first["actual"] is None
    assert first["assertion_revision"] == rev
    after = engine.run([BT], expected_revisions={BT: rev})["results"][0]
    assert after["status"] == "passed" and after["assertion_completed"]
    assert after["assertion_revision"] == rev


def test_timeout_and_cancel_after_observation_are_not_completed_assertions(engine):
    rev = get_case(BT).identity()["assertion_revision"]
    timed_out = engine.run([BT], case_delay_s=.15, timeout_s=.01, expected_revisions={BT: rev})
    t = timed_out["results"][0]
    assert t["status"] == "error" and t["outcome_kind"] == "infrastructure_error"
    assert not t["assertion_completed"] and not t["execution_started"]
    def cancel_during_telemetry(event):
        if event["type"] == "telemetry":
            engine.cancel()
    partial = engine.run([BT], on_event=cancel_during_telemetry)["results"][0]
    assert partial["status"] == "cancelled" and partial["outcome_kind"] == "cancelled"
    assert partial["execution_started"] and not partial["assertion_completed"]
    assert partial["actual"] is True  # Partial observation is not a valid pass.


def test_revision_independent_of_checkout_path_and_crlf_but_changes_with_simulator_logic(tmp_path):
    import shutil

    source = Path(__file__).resolve().parents[1]
    copy_dir = tmp_path / "engine"
    shutil.copytree(source, copy_dir, ignore=shutil.ignore_patterns("__pycache__", "tests", "*.pyc"))
    for file in copy_dir.rglob("*"):
        if file.suffix in (".py", ".dbc"):
            text = file.read_text(encoding="utf-8")
            file.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))

    def copied_revision():
        code = "from engine.cases import get_case; print(get_case('CAB-BT-001').identity()['assertion_revision'])"
        # Explicitly import the isolated copy only, not the original working tree.
        return subprocess.check_output(
            [sys.executable, "-B", "-c", code],
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(tmp_path)},
            text=True,
            timeout=20,
        ).strip()

    original = get_case(BT).identity()["assertion_revision"]
    assert copied_revision() == original
    simulator_copy = copy_dir / "simulator.py"
    text = simulator_copy.read_text(encoding="utf-8")
    old = "self.state.bluetooth_connected = bool(connected and not self._last_bt_timeout)"
    assert old in text
    simulator_copy.write_text(text.replace(old, "self.state.bluetooth_connected = False"), encoding="utf-8")
    assert copied_revision() != original
