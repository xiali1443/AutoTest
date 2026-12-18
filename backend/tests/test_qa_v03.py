"""v0.3 backend regressions: contradictory evidence, multi-device queue, nonfinite JSON."""
from dataclasses import replace
from datetime import datetime,timedelta,timezone
import time
from fastapi.testclient import TestClient
import pytest
from app.main import create_app
from app.core.config import Settings
from app.models.entities import Result
from sqlalchemy import select

API="/api/v1"; BT="CAB-BT-001"; VOL="CAB-VOL-001"; D="virtual-01"
def login(c):
    r=c.post(API+"/auth/login",json={"username":"admin","password":"admin123"})
    c.headers["Authorization"]="Bearer "+r.json()["access_token"]

@pytest.fixture
def cfg(tmp_path):
    return replace(Settings.from_env(),database_url=f"sqlite:///{tmp_path/'v03.sqlite'}",demo=True,engine_mode="real",queue_mode="local",case_delay_s=.08,local_workers=4)

@pytest.fixture
def c(cfg):
    with TestClient(create_app(cfg)) as cc: login(cc);yield cc

def submit(c,ids,**kw):
    r=c.post(API+"/runs",json={"name":"QA v03","device_id":D,"case_ids":ids,**kw})
    assert r.status_code==201,r.text
    return r.json()["id"]

def wait(c,rid,pred=lambda r:r["status"] not in {"queued","running"},timeout=15):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        r=c.get(API+"/runs/"+rid).json()
        if pred(r):return r
        time.sleep(.03)
    pytest.fail(f"timeout {rid}: {r}")

def test_latest_overall_contradictory_and_manual(c):
    before=submit(c,[BT],faults=["bluetooth_timeout"]);wait(c,before)
    did=c.post(API+"/defects",json={"title":"BT","case_id":BT,"run_id":before}).json()["id"]
    older=submit(c,[BT],faults=[]);wait(c,older)
    newer=submit(c,[BT],faults=["bluetooth_timeout"]);wait(c,newer)
    candidates=c.get(API+"/defects/"+did+"/retest-candidates").json()["items"]
    by={x["run_id"]:x for x in candidates}
    assert by[newer]["latest"] and not by[newer]["eligible_for_resolution"]
    assert by[older]["superseded_by"]==newer and not by[older]["eligible_for_resolution"]
    for ids in ([older],[older,newer],[newer]):
        r=c.patch(API+"/defects/"+did,json={"status":"resolved","retest_run_ids":ids,"resolution_method":"retest"})
        assert r.status_code==422,r.text
        assert c.get(API+"/defects/"+did).json()["status"]=="open"
    r=c.patch(API+"/defects/"+did,json={"status":"resolved","resolution_reason":"without explicit method"})
    assert r.status_code==422
    r=c.patch(API+"/defects/"+did,json={"status":"resolved","resolution_method":"manual","resolution_reason":"人工接受已知失败","retest_run_ids":[older,newer]})
    assert r.status_code==200 and r.json()["resolution_method"]=="manual"
    c.patch(API+"/defects/"+did,json={"status":"open"})
    latest=submit(c,[BT],faults=[]);wait(c,latest)
    r=c.patch(API+"/defects/"+did,json={"status":"resolved","resolution_method":"retest","retest_run_ids":[newer,older,latest]})
    assert r.status_code==200,r.text
    assert r.json()["resolution_method"]=="retest"

def test_equal_finish_conflict_blocks(c):
    baseline=submit(c,[BT],faults=["bluetooth_timeout"]);wait(c,baseline)
    did=c.post(API+"/defects",json={"title":"tie","case_id":BT,"run_id":baseline}).json()["id"]
    a=submit(c,[BT],faults=[]);wait(c,a)
    b=submit(c,[BT],faults=["bluetooth_timeout"]);wait(c,b)
    with c.app.state.db.session() as s:
        result=s.scalar(select(Result).where(Result.run_id==b))
        s.scalar(select(Result).where(Result.run_id==a)).finished_at=result.finished_at
    items=c.get(API+"/defects/"+did+"/retest-candidates").json()["items"]
    assert {x["run_id"] for x in items if x["latest"]}=={a,b}
    assert not any(x["eligible_for_resolution"] for x in items)
    assert c.patch(API+"/defects/"+did,json={"status":"resolved","retest_run_ids":[a]}).status_code==422

def test_independent_devices_parallel_and_cancel(c):
    dev2=c.post(API+"/devices",json={"name":"independent"}).json()["id"]
    c.app.state.scheduler.case_delay_s=.42
    ids=[x["id"] for x in c.get(API+"/engine/cases?page_size=100").json()["items"][:10]]
    a=submit(c,ids);wait(c,a,lambda r:r["status"]=="running")
    same=submit(c,[BT])
    other=submit(c,[BT],device_id=dev2)
    assert wait(c,other,timeout=2)["status"]=="passed"
    assert c.get(API+"/runs/"+a).json()["status"]=="running"
    assert c.get(API+"/runs/"+same).json()["status"]=="queued"
    assert c.post(API+"/runs/"+a+"/cancel").status_code==200
    assert wait(c,a)["status"]=="cancelled"
    assert wait(c,same)["status"]=="passed"
    assert c.get(API+"/runs/"+other).json()["status"]=="passed"

def test_shutdown_joins_and_restart_preserves_queued(cfg):
    settings=replace(cfg,case_delay_s=1.0,local_workers=2)
    with TestClient(create_app(settings)) as c:
        login(c)
        dev2=c.post(API+"/devices",json={"name":"shutdown other"}).json()["id"]
        a=submit(c,[BT,VOL]);b=submit(c,[BT,VOL],device_id=dev2)
        wait(c,a,lambda r:r["status"]=="running");wait(c,b,lambda r:r["status"]=="running")
        future=submit(c,[BT],scheduled_at=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat())
    import threading
    assert not [t for t in threading.enumerate() if t.name.startswith("autotest-")]
    with TestClient(create_app(settings)) as c:
        login(c)
        for rid in (a,b): assert c.get(API+"/runs/"+rid).json()["status"]=="cancelled"
        assert c.get(API+"/runs/"+future).json()["status"]=="queued"
        assert all(d["active_run_id"] is None for d in c.get(API+"/devices").json()["items"])
        assert wait(c,submit(c,[BT]))["status"]=="passed"

def test_nonfinite_create_patch_import_no_persist(c):
    count=c.get(API+"/cases").json()["total"]
    for value in ("NaN","Infinity","-Infinity",'{"x":[NaN]}',"1e1000"):
        body='{"name":"bad-finite","module":"cockpit","script_ref":"CAB-BT-001","expected":'+value+'}'
        r=c.post(API+"/cases",content=body,headers={"Content-Type":"application/json"})
        assert r.status_code==422,r.text
    assert c.get(API+"/cases").json()["total"]==count
    original=c.get(API+"/cases/"+BT).json()
    r=c.patch(API+"/cases/"+BT,content='{"expected":{"a":NaN}}',headers={"Content-Type":"application/json"})
    assert r.status_code==422 and c.get(API+"/cases/"+BT).json()==original
    import csv,io
    f=io.StringIO();writer=csv.writer(f)
    writer.writerow(["name","module","priority","steps","expected","script_ref","autotest_encoding"])
    writer.writerow(["bad","cockpit","high","[]","NaN",BT,"json-v2"])
    r=c.post(API+"/cases/import",files={"file":("bad.csv",f.getvalue().encode(),"text/csv")})
    assert r.status_code==422 and c.get(API+"/cases").json()["total"]==count
    assert c.patch(API+"/cases/"+BT,json={"expected":None}).json()["expected"] is None
    assert c.patch(API+"/cases/"+BT,json={"expected":"NaN"}).json()["expected"]=="NaN"
