"""Independent v0.2 regression criteria derived from the approved v0.1 acceptance report. Run from the repo root.
Use only isolated SQLite and the original virtual simulation. No hardware.
"""
import time
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient

ROOT = Path.cwd()
assert (ROOT / "backend/app/main.py").exists(), "Run in the AutoTest project root"
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]
from app.main import create_app
from app.core.config import Settings

A = "/api/v1"
BT = "CAB-BT-001"
VOL = "CAB-VOL-001"
D = "virtual-01"

@pytest.fixture
def client(tmp_path):
    cfg = replace(Settings.from_env(), database_url=f"sqlite:///{tmp_path/'review.sqlite'}",
                  demo=True, engine_mode="real", queue_mode="local", case_delay_s=.16)
    with TestClient(create_app(cfg)) as c:
        login=c.post(A+"/auth/login",json={"username":"admin","password":"admin123"})
        assert login.status_code == 200
        c.headers["Authorization"]="Bearer "+login.json()["access_token"]
        yield c

def submit(c, ids, **changes):
    data={"name":"review","case_ids":ids,"device_id":D,**changes}
    r=c.post(A+"/runs",json=data)
    assert r.status_code==201,r.text
    return r.json()["id"]

def wait(c,rid,condition=lambda r:r["status"] not in ("running","queued"),timeout=12):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        r=c.get(A+"/runs/"+rid).json()
        if condition(r): return r
        time.sleep(.02)
    pytest.fail(f"task not ready after {timeout}s: {r['status']}")

def inject(c):
    assert c.post(A+"/faults",json={"device_id":D,"faults":["bluetooth_timeout"]}).status_code==200

def test_control_real_assertion_and_fault_detection(client):
    c=client
    rid=submit(c,[BT,"CAB-BT-004"],faults=["bluetooth_timeout"])
    assert wait(c,rid)["status"]=="failed"
    rows=c.get(A+"/runs/"+rid+"/results").json()["items"]
    assert [(x["case_id"],x["status"]) for x in rows]==[(BT,"failed"),("CAB-BT-004","passed")]
    assert rows[0]["expected"] is True and rows[0]["actual"] is False

def test_control_same_script_pass_after_actual_recovery(client):
    c=client
    before=submit(c,[BT],faults=["bluetooth_timeout"])
    assert wait(c,before)["status"]=="failed"
    after=submit(c,[BT],faults=[])
    assert wait(c,after)["status"]=="passed"
    diff=c.get(A+"/reports/compare",params={"left_run_id":before,"right_run_id":after}).json()
    print("same script, real recovery, fixed:",diff["fixed"])
    assert diff["fixed"]==1

def test_change_of_script_must_not_count_as_fix(client):
    c=client
    x=c.post(A+"/cases",json={"name":"Bluetooth check","module":"cockpit","script_ref":BT}).json()["id"]
    inject(c)
    before=submit(c,[x])
    assert wait(c,before)["status"]=="failed"
    assert c.patch(A+"/cases/"+x,json={"script_ref":VOL}).status_code==200
    retry=c.post(A+"/runs/"+before+"/retry")
    assert retry.status_code==201,retry.text
    after=retry.json()["id"]
    assert wait(c,after)["status"]=="failed"
    rr=c.get(A+"/runs/"+after+"/results").json()["items"][0]
    assert rr["script_ref"]==BT and rr["actual"] is False
    diff=c.get(A+"/reports/compare",params={"left_run_id":before,"right_run_id":after}).json()
    assert diff["fixed"]==0
    latest=c.post(A+"/runs/"+before+"/retry-latest")
    assert latest.status_code==201,latest.text
    latest_id=latest.json()["id"]
    assert wait(c,latest_id)["status"]=="passed"
    diff=c.get(A+"/reports/compare",params={"left_run_id":before,"right_run_id":latest_id}).json()
    assert diff["fixed"]==0 and diff["not_comparable"]==1
    assert diff["items"][0]["comparable"] is False and diff["items"][0]["reason"]
    assert c.post(A+"/faults",json={"device_id":D,"faults":[]}).status_code==200
    again=c.post(A+"/runs/"+before+"/retry")
    assert again.status_code==201,again.text
    assert wait(c,again.json()["id"])["status"]=="passed"
    assert c.get(A+"/reports/compare",params={"left_run_id":before,"right_run_id":again.json()["id"]}).json()["fixed"]==1

def test_defect_retest_needs_its_own_case(client):
    c=client
    rid=submit(c,[BT],faults=["bluetooth_timeout"])
    assert wait(c,rid)["status"]=="failed"
    did=c.post(A+"/defects",json={"title":"BT unavailable","case_id":BT,"run_id":rid}).json()["id"]
    other=submit(c,[VOL])
    assert wait(c,other)["status"]=="passed"
    r=c.patch(A+"/defects/"+did,json={"retest_run_ids":[other],"status":"resolved"})
    assert r.status_code in (409,422), "A volume-only run was linked to a Bluetooth issue"
    assert c.get(A+"/defects/"+did).json()["status"]=="open"
    assert c.patch(A+"/cases/"+BT,json={"script_ref":VOL}).status_code==200
    rebound=submit(c,[BT]);assert wait(c,rebound)["status"]=="passed"
    r=c.patch(A+"/defects/"+did,json={"retest_run_ids":[rebound],"status":"resolved"})
    assert r.status_code in (409,422)
    retry=c.post(A+"/runs/"+rid+"/retry");assert retry.status_code==201,retry.text
    recovered=retry.json()["id"];assert wait(c,recovered)["status"]=="passed"
    candidates=c.get(A+"/defects/"+did+"/retest-candidates").json()["items"]
    assert recovered in {v["run_id"] for v in candidates}
    assert other not in {v["run_id"] for v in candidates}
    assert rebound not in {v["run_id"] for v in candidates}
    good=c.patch(A+"/defects/"+did,json={"retest_run_ids":[recovered],"status":"resolved","resolution_method":"retest"})
    assert good.status_code==200,good.text
    assert good.json()["resolution_method"]=="retest"

def test_manual_resolution_distinct_from_retest(client):
    c=client
    rid=submit(c,[BT],faults=["bluetooth_timeout"])
    assert wait(c,rid)["status"]=="failed"
    did=c.post(A+"/defects",json={"title":"Manual","case_id":BT,"run_id":rid}).json()["id"]
    assert c.patch(A+"/defects/"+did,json={"status":"resolved"}).status_code in (409,422)
    assert c.patch(A+"/defects/"+did,json={"status":"resolved","resolution_method":"manual","resolution_reason":" "}).status_code in (409,422)
    r=c.patch(A+"/defects/"+did,json={"status":"resolved","resolution_method":"manual","resolution_reason":"Manual demonstration, no verified retest"})
    assert r.status_code==200,r.text
    d=r.json();assert d["resolution_method"]=="manual" and d["resolution_reason"] and d["resolved_by"]=="admin" and d["resolved_at"]
    assert not d["retest_run_ids"]

def test_ready_work_behind_100_future_runs(client):
    c=client
    future=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    scheduled=[submit(c,[VOL],scheduled_at=future) for _ in range(100)]
    now_id=submit(c,[BT])
    assert wait(c,now_id,timeout=8)["status"]=="passed"
    assert c.get(A+"/runs/"+scheduled[0]).json()["status"]=="queued"
    assert c.get(A+"/runs/"+scheduled[-1]).json()["status"]=="queued"

def test_report_rate_matches_page_for_cancelled_run(client):
    c=client
    c.app.state.scheduler.case_delay_s=.55
    rid=submit(c,[BT,VOL,"CAB-BT-003","CAB-BT-004"])
    wait(c,rid,lambda r:r["passed"]==1)
    time.sleep(.10)
    c.post(A+"/runs/"+rid+"/cancel")
    assert wait(c,rid)["status"]=="cancelled"
    summary=c.get(A+"/runs/"+rid+"/report?format=json").json()
    results=summary["results"]
    expected={"planned":4,"executed":2,"asserted":1,"passed":1,"failed":0,"cancelled":1,"error":0,"not_run":2,"pass_rate":100.0,"completion_rate":50.0}
    assert {k:summary[k] for k in expected}==expected
    assert {k:summary["summary"][k] for k in expected}==expected
    html=c.get(A+"/runs/"+rid+"/report").text
    assert "100" in html and "50" in html
    future=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    pending=submit(c,[BT],scheduled_at=future)
    c.post(A+"/runs/"+pending+"/cancel")
    assert wait(c,pending)["status"]=="cancelled"
    zero=c.get(A+"/runs/"+pending+"/report?format=json").json()
    assert zero["planned"]==1 and zero["executed"]==zero["asserted"]==0
    assert zero["not_run"]==1 and zero["pass_rate"] is None and zero["completion_rate"]==0

def test_cancelled_then_passed_does_not_mean_fixed(client):
    c=client
    c.app.state.scheduler.case_delay_s=.45
    rid=submit(c,[BT,VOL,"CAB-BT-003","CAB-BT-004"])
    wait(c,rid,lambda r:r["passed"]==1)
    time.sleep(.12)
    c.post(A+"/runs/"+rid+"/cancel")
    assert wait(c,rid)["status"]=="cancelled"
    rows=c.get(A+"/runs/"+rid+"/results").json()["items"]
    assert [row["status"] for row in rows]==["passed","cancelled"]
    after=submit(c,[BT,VOL])
    assert wait(c,after)["status"]=="passed"
    diff=c.get(A+"/reports/compare",params={"left_run_id":rid,"right_run_id":after}).json()
    print("cancelled then passed, fixed:",diff["fixed"])
    assert diff["fixed"]==0, "The cancelled assertion never failed"
    rev=c.get(A+"/reports/compare",params={"left_run_id":after,"right_run_id":rid}).json()
    assert rev["regressions"]==0
    item=next(v for v in diff["items"] if v["case_id"]==VOL)
    assert item["left_status"]=="cancelled" and item["right_status"]=="passed"

@pytest.mark.parametrize("fmt,mime",[("xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),("csv","text/csv")])
def test_expected_value_roundtrip(client,fmt,mime):
    c=client
    for n,v in enumerate([True,False,0,None,3.15,{"state":True},["x",False],"false","123","null","=1+1","@literal","+1"]):
        r=c.post(A+"/cases",json={"name":f"Type QA {n}","module":"cockpit","script_ref":BT,"expected":v})
        assert r.status_code==201,r.text
    cases=c.get(A+"/cases?page_size=100").json()["items"]
    expected={x["name"]:json.dumps(x["expected"],sort_keys=True,ensure_ascii=False) for x in cases}
    buf=c.get(A+"/cases/export?format="+fmt).content
    if fmt=="xlsx":
        from openpyxl import load_workbook
        from io import BytesIO
        wb=load_workbook(BytesIO(buf),read_only=True)
        try:assert all(cell.data_type!="f" for row in wb.active for cell in row)
        finally:wb.close()
    r=c.post(A+"/cases/import",files={"file":("roundtrip."+fmt,buf,mime)})
    assert r.status_code==200,r.text[:300]
    assert len(r.json()["items"])==len(cases)
    assert {x["name"]:json.dumps(x["expected"],sort_keys=True,ensure_ascii=False) for x in r.json()["items"]}==expected

def test_retry_with_identical_explicit_request_after_fault_change(client):
    c=client
    c.headers["Idempotency-Key"]="review-test-key"
    payload={"name":"identify retry","case_ids":[BT],"device_id":D}
    r=c.post(A+"/runs",json=payload)
    rid=r.json()["id"]
    assert wait(c,rid)["status"]=="passed"
    inject(c)
    again=c.post(A+"/runs",json=payload)
    print("idempotent replay after device state change",again.status_code)
    assert again.status_code in (200,201) and again.json()["id"]==rid
    assert again.json()["faults"]==[]
    conflict=c.post(A+"/runs",json={**payload,"faults":[]})
    assert conflict.status_code==409
    assert c.post(A+"/faults",json={"device_id":D,"faults":["device_offline"]}).status_code==200
    offline=c.post(A+"/runs",json=payload)
    assert offline.status_code in (200,201) and offline.json()["id"]==rid
