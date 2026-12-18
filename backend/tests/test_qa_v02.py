"""Independent QA regressions, all using registered local virtual simulator assertions."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import BytesIO
import time
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, text
from alembic import command
from alembic.config import Config
from pathlib import Path
from app.main import create_app
from app.core.config import Settings
from app.services.evidence import report_stats,compare_item
from app.repositories.database import Database

A="/api/v1";BT="CAB-BT-001";VOL="CAB-VOL-001";D="virtual-01"

def auth(c):
    token=c.post(A+"/auth/login",json={"username":"admin","password":"admin123"}).json()["access_token"]
    c.headers["Authorization"]="Bearer "+token

@pytest.fixture
def cfg(tmp_path):
    return replace(Settings.from_env(),database_url=f"sqlite:///{tmp_path/'qa-v02.db'}",demo=True,engine_mode="real",queue_mode="local",case_delay_s=.12)

@pytest.fixture
def c(cfg):
    with TestClient(create_app(cfg)) as client:
        auth(client);yield client

def submit(c,ids,**other):
    r=c.post(A+"/runs",json={"name":"QA","device_id":D,"case_ids":ids,**other})
    assert r.status_code==201,r.text
    return r.json()["id"]

def wait(c,rid,predicate=lambda r:r["status"] not in {"queued","running"},timeout=12):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        r=c.get(A+"/runs/"+rid).json()
        if predicate(r): return r
        time.sleep(.025)
    pytest.fail(f"run {rid} did not reach state: {r}")

def compare(c,a,b): return c.get(A+"/reports/compare",params={"left_run_id":a,"right_run_id":b}).json()
def fault(c,values):
    assert c.post(A+"/faults",json={"faults":values}).status_code==200

def test_A_original_retry_vs_explicit_latest_and_true_recovery(c):
    cid=c.post(A+"/cases",json={"name":"业务蓝牙","module":"cockpit","script_ref":BT}).json()["id"]
    fault(c,["bluetooth_timeout"]);old=submit(c,[cid])
    assert wait(c,old)["status"]=="failed"
    pin=c.get(A+"/runs/"+old).json()["execution_snapshots"][0]
    assert pin["script_ref"]==BT and len(pin["assertion_revision"])==64
    assert c.patch(A+"/cases/"+cid,json={"script_ref":VOL}).status_code==200
    same=c.post(A+"/runs/"+old+"/retry").json()["id"]
    assert wait(c,same)["status"]=="failed"
    assert c.get(A+"/runs/"+same).json()["execution_snapshots"][0]==pin
    newer=c.post(A+"/runs/"+old+"/retry-latest").json()["id"]
    assert wait(c,newer)["status"]=="passed"
    diff=compare(c,old,newer)
    assert diff["fixed"]==0 and diff["items"][0]["change"]=="not_comparable"
    assert diff["items"][0]["left_snapshot"]["script_ref"]==BT
    assert diff["items"][0]["right_snapshot"]["script_ref"]==VOL
    fault(c,[])
    recovered=c.post(A+"/runs/"+old+"/retry").json()["id"]
    assert wait(c,recovered)["status"]=="passed"
    diff=compare(c,old,recovered)
    assert diff["fixed"]==1 and diff["conditions_changed"] and diff["items"][0]["comparable"]

def test_B_related_pass_failure_and_manual_audit(c):
    before=submit(c,[BT],faults=["bluetooth_timeout"]);wait(c,before)
    defect=c.post(A+"/defects",json={"title":"故障","run_id":before,"case_id":BT}).json()["id"]
    unrelated=submit(c,[VOL]);wait(c,unrelated)
    assert c.patch(A+"/defects/"+defect,json={"status":"resolved","retest_run_ids":[unrelated]}).status_code==422
    failed=submit(c,[BT],faults=["bluetooth_timeout"]);wait(c,failed)
    assert c.patch(A+"/defects/"+defect,json={"status":"resolved","retest_run_ids":[failed]}).status_code==422
    passed=submit(c,[BT],faults=[]);wait(c,passed)
    eligible=c.get(A+"/defects/"+defect+"/retest-candidates").json()["items"]
    assert {x["run_id"] for x in eligible}=={failed,passed}
    resolved=c.patch(A+"/defects/"+defect,json={"status":"resolved","retest_run_ids":[passed],"resolution_method":"retest"})
    assert resolved.status_code==200,resolved.text
    assert resolved.json()["resolution_method"]=="retest" and resolved.json()["resolved_by"]=="admin"
    assert c.patch(A+"/defects/"+defect,json={"status":"open"}).json()["resolution_method"] is None
    bad=c.patch(A+"/defects/"+defect,json={"status":"resolved","resolution_method":"manual","resolution_reason":" "})
    assert bad.status_code==422
    manual=c.patch(A+"/defects/"+defect,json={"status":"closed","resolution_method":"manual","resolution_reason":"人工风险接受，未证明修复","retest_run_ids":[]})
    assert manual.status_code==200,manual.text
    assert manual.json()["resolution_reason"]=="人工风险接受，未证明修复"
    assert manual.json()["resolved_at"] and manual.json()["resolution_method"]=="manual"
    records=c.get(A+"/audit?page_size=100").json()["items"]
    assert any(x["action"]=="defect.resolve" and x["details"]["method"]=="manual" and x["details"]["actor"]=="admin" for x in records)

def test_C_due_behind_100_future_and_reserved(c):
    future=(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    for _ in range(100): submit(c,[VOL],scheduled_at=future)
    immediate=submit(c,[BT]);assert wait(c,immediate,timeout=4)["status"]=="passed"
    # Reserve a different virtual device for admin; tester submits >100 blocked arrivals.
    other=c.post(A+"/devices",json={"name":"other"}).json()["id"]
    start=datetime.now(timezone.utc)+timedelta(milliseconds=100)
    end=start+timedelta(hours=1)
    assert c.post(A+f"/devices/{other}/reservations",json={"starts_at":start.isoformat(),"ends_at":end.isoformat()}).status_code==201
    time.sleep(.15)
    login=c.post(A+"/auth/login",json={"username":"tester","password":"tester123"}).json()
    c.headers["Authorization"]="Bearer "+login["access_token"]
    for _ in range(101): submit(c,[VOL],device_id=other)
    free=submit(c,[BT]);assert wait(c,free,timeout=4)["status"]=="passed"

def test_D_E_cancel_metrics_and_missing_vs_regression(c):
    c.app.state.scheduler.case_delay_s=.45
    ids=[BT,VOL,"CAB-BT-003","CAB-BT-004"]
    before=submit(c,ids);wait(c,before,lambda r:r["passed"]==1);time.sleep(.12)
    c.post(A+"/runs/"+before+"/cancel");assert wait(c,before)["status"]=="cancelled"
    summary=c.get(A+"/runs/"+before+"/report?format=json").json()
    assert summary["planned"]==4 and summary["asserted"]==summary["passed"]==1 and summary["pass_rate"]==100
    assert summary["cancelled"]>=1 and summary["not_run"]+summary["executed"]==4
    assert summary["completion_rate"]==summary["executed"]/4*100
    assert summary["summary"]["pass_rate"]==100
    c.app.state.scheduler.case_delay_s=.05
    after=submit(c,ids);wait(c,after)
    fwd=compare(c,before,after);back=compare(c,after,before)
    assert fwd["fixed"]==back["regressions"]==0
    assert any(x["change"]=="cancelled" for x in fwd["items"])
    assert any(x["change"]=="not_run" for x in fwd["items"])
    html=c.get(A+"/runs/"+before+"/report").text
    assert "通过率 100.0%" in html and "有效断言 1" in html
    wb=load_workbook(BytesIO(c.get(A+"/runs/"+before+"/report?format=xlsx").content))
    hdr,vals=list(wb["Summary"].values)
    assert dict(zip(hdr,vals))["pass_rate"]==100
    assert report_stats(2,[])["pass_rate"] is None
    script={"script_ref":BT,"assertion_revision":"a"*64}
    row=dict(script,status="passed");err=dict(script,status="error")
    assert compare_item(BT,script,script,err,row)["change"]=="error"

@pytest.mark.parametrize("fmt",["xlsx","csv"])
def test_F_typed_roundtrip_and_formula_safety(c,fmt):
    custom=[None,True,False,42,-3.5,{"nested":[1,"true",False]},["false",None],"true","null","123","=SUM(A1:A2)","'=literal",""]
    for i,v in enumerate(custom):
        r=c.post(A+"/cases",json={"name":f"=unsafe-{i}","module":"cockpit","script_ref":BT,"expected":v,"steps":["=formula","true"]})
        assert r.status_code==201,r.text
    original={x["name"]:x for x in c.get(A+"/cases?page_size=200").json()["items"]}
    buf=c.get(A+"/cases/export?format="+fmt).content
    if fmt=="xlsx":
        wb=load_workbook(BytesIO(buf),data_only=False)
        assert all(cell.data_type!="f" for row in wb.active for cell in row)
    r=c.post(A+"/cases/import",files={"file":("roundtrip."+fmt,buf,"application/octet-stream")})
    assert r.status_code==200,r.text
    assert len(r.json()["items"])==len(original)
    for item in r.json()["items"]:
        prior=original[item["name"]]
        assert type(item["expected"])==type(prior["expected"]) and item["expected"]==prior["expected"]
        assert item["steps"]==prior["steps"]

def test_G_replay_original_before_mutable_device_validation(c):
    body={"name":"same","case_ids":[BT],"device_id":D};headers={"Idempotency-Key":"original"}
    original=c.post(A+"/runs",json=body,headers=headers).json()["id"]
    wait(c,original)
    fault(c,["device_offline"])
    repeated=c.post(A+"/runs",json=body,headers=headers)
    assert repeated.status_code==201 and repeated.json()["id"]==original
    assert repeated.json()["faults"]==[]
    assert c.post(A+"/runs",json=dict(body,faults=[]),headers=headers).status_code==409

def test_legacy_schema_upgrade_and_restart(tmp_path):
    # Build v0.1 schema and imitate the unversioned create_all path with real persisted rows.
    dbpath=tmp_path/"legacy.db";url=f"sqlite:///{dbpath}"
    engine=create_engine(url)
    cfg=Config(str(Path(__file__).resolve().parents[1]/"alembic.ini"))
    with engine.begin() as conn:
        cfg.attributes["connection"]=conn;command.upgrade(cfg,"68d40025e07b")
        conn.execute(text("DROP TABLE alembic_version"))
        conn.exec_driver_sql("INSERT INTO projects (id,name,description,versions,modules,created_at) VALUES ('old','Legacy','','[]','[]','2026-01-01T00:00:00Z')")
        conn.exec_driver_sql("INSERT INTO users (id,username,display_name,role,password_hash) VALUES ('old-user','old-user','Old','admin','dummy')")
        conn.exec_driver_sql("INSERT INTO devices (id,project_id,name,kind,status,heartbeat_at,faults) VALUES ('old-device','old','Old','virtual','online','2026-01-01T00:00:00Z','[]')")
        conn.exec_driver_sql("INSERT INTO runs (id,project_id,name,device_id,creator_id,case_ids,snapshots,faults,status,progress,total,passed,failed,cancel_requested,created_at,timeout_s) VALUES ('old-run','old','Old','old-device','old-user','[\"CAB-BT-001\"]','[{\"id\":\"CAB-BT-001\",\"script_ref\":\"CAB-BT-001\",\"version\":1}]','[]','failed',100,1,0,1,0,'2026-01-01T00:00:00Z',120)")
        conn.exec_driver_sql("INSERT INTO defects (id,project_id,title,severity,status,assignee,description,retest_run_ids,created_at,updated_at) VALUES ('old-def','old','Legacy','high','resolved','','','[]','2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')")
    engine.dispose()
    settings=replace(Settings.from_env(),database_url=url,demo=True,engine_mode="real",queue_mode="local",case_delay_s=.05)
    for _ in range(2):
        with TestClient(create_app(settings)) as client:
            auth(client)
            assert client.get(A+"/runs/old-run").json()["name"]=="Old"
            assert client.post(A+"/runs/old-run/retry").status_code==409
            d=client.get(A+"/defects/old-def").json()
            assert d["resolution_method"]=="legacy_unverified" and d["resolved_by"] is None
    with create_engine(url).connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar()=="8af02c11b202"
