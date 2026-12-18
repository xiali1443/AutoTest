"""Independent v0.3 regressions for the v0.2 QA findings (virtual only)."""
from __future__ import annotations
from dataclasses import replace
import time
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.config import Settings

A="/api/v1"
BT="CAB-BT-001"
VOL="CAB-VOL-001"
D="virtual-01"

@pytest.fixture
def client(tmp_path):
    cfg=replace(Settings.from_env(),database_url=f"sqlite:///{tmp_path/'v03qa.sqlite'}",
                demo=True,engine_mode="real",queue_mode="local",case_delay_s=.07)
    with TestClient(create_app(cfg)) as c:
        login=c.post(A+"/auth/login",json={"username":"admin","password":"admin123"})
        assert login.status_code==200
        c.headers["Authorization"]="Bearer "+login.json()["access_token"]
        yield c

def submit(c,ids,device=D,faults=()):
    r=c.post(A+"/runs",json={"name":"Independent v0.3 QA","case_ids":ids,"device_id":device,"faults":list(faults)})
    assert r.status_code==201,r.text
    return r.json()["id"]

def wait(c,rid,predicate=lambda r:r["status"] not in ("queued","running"),timeout=15):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        r=c.get(A+"/runs/"+rid).json()
        if predicate(r):return r
        time.sleep(.02)
    pytest.fail(f"Run {rid} not ready: {r}")

def test_latest_comparable_failure_cannot_be_overruled_by_older_pass(client):
    c=client
    failure=submit(c,[BT],faults=["bluetooth_timeout"])
    assert wait(c,failure)["status"]=="failed"
    defect=c.post(A+"/defects",json={"title":"BT test","case_id":BT,"run_id":failure})
    assert defect.status_code==201
    did=defect.json()["id"]
    passed=submit(c,[BT])
    assert wait(c,passed)["status"]=="passed"
    later_failed=submit(c,[BT],faults=["bluetooth_timeout"])
    assert wait(c,later_failed)["status"]=="failed"
    candidates=c.get(A+"/defects/"+did+"/retest-candidates?page_size=100").json()["items"]
    rows={r["run_id"]:r for r in candidates}
    assert rows[later_failed]["latest"] is True
    assert rows[later_failed]["eligible_for_resolution"] is False
    assert rows[passed]["eligible_for_resolution"] is False
    assert rows[passed]["superseded_by"]==later_failed
    for selected in ([passed,later_failed],[passed]):
        r=c.patch(A+"/defects/"+did,json={"status":"resolved","resolution_method":"retest","retest_run_ids":selected})
        assert r.status_code in (409,422),r.text
        assert c.get(A+"/defects/"+did).json()["status"]=="open"
    latest_pass=submit(c,[BT])
    assert wait(c,latest_pass)["status"]=="passed"
    rows={r["run_id"]:r for r in c.get(A+"/defects/"+did+"/retest-candidates?page_size=100").json()["items"]}
    assert rows[latest_pass]["eligible_for_resolution"] is True and rows[latest_pass]["latest"] is True
    r=c.patch(A+"/defects/"+did,json={"status":"resolved","resolution_method":"retest","retest_run_ids":[latest_pass]})
    assert r.status_code==200,r.text
    assert r.json()["resolution_method"]=="retest"

def test_free_device_progresses_while_another_device_is_active(client):
    c=client
    r=c.post(A+"/devices",json={"name":"Independent virtual device B"})
    assert r.status_code==201,r.text
    other=r.json()["id"]
    catalog=c.get(A+"/cases?page_size=100").json()["items"]
    ids=[x["id"] for x in catalog[:12]]
    assert len(ids)==12
    c.app.state.scheduler.case_delay_s=.45
    long=submit(c,ids)
    assert wait(c,long,lambda r:r["status"]=="running")["status"]=="running"
    same=submit(c,[VOL])
    parallel=submit(c,[BT],device=other)
    assert wait(c,parallel,timeout=8)["status"]=="passed"
    # A long registered task must still be executing; A's other task queued.
    assert c.get(A+"/runs/"+long).json()["status"]=="running"
    assert c.get(A+"/runs/"+same).json()["status"]=="queued"
    assert c.post(A+"/runs/"+long+"/cancel").status_code==200
    assert wait(c,long)["status"]=="cancelled"
    assert wait(c,same)["status"]=="passed"

@pytest.mark.parametrize("value", ["NaN","Infinity","-Infinity","{\"nested\":[1,NaN]}"])
def test_nonfinite_metadata_rejected_without_persisting_invalid_value(client,value):
    c=client
    raw='{"name":"Nonfinite QA","module":"cockpit","script_ref":"CAB-BT-001","expected":'+value+'}'
    r=c.post(A+"/cases",content=raw,headers={"Content-Type":"application/json"})
    assert r.status_code in (400,422),r.text
    original=c.get(A+"/cases/"+BT).json()
    patch='{"expected":'+value+'}'
    r=c.patch(A+"/cases/"+BT,content=patch,headers={"Content-Type":"application/json"})
    assert r.status_code in (400,422),r.text
    fresh=c.get(A+"/cases/"+BT)
    assert fresh.status_code==200 and fresh.json()["expected"]==original["expected"]
    # List endpoint remains serializable; no nonfinite payload persisted.
    rows=c.get(A+"/cases?page_size=100")
    assert rows.status_code==200 and all(x["name"]!="Nonfinite QA" for x in rows.json()["items"])
