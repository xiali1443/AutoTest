from __future__ import annotations
import time
from dataclasses import replace
from datetime import datetime,timezone,timedelta
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.main import create_app
import pytest

API="/api/v1"

def login(client,user="admin"):
    response=client.post(API+"/auth/login",json={"username":user,"password":user+"123"})
    assert response.status_code==200,response.text
    token=response.json()["access_token"]
    client.headers["Authorization"]="Bearer "+token
    return token

def wait_terminal(client,rid):
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        response=client.get(API+"/runs/"+rid)
        assert response.status_code==200,response.text
        run=response.json()
        if run["status"] not in ("queued","running"): return run
        time.sleep(.05)
    pytest.fail("run did not complete")

@pytest.fixture
def config(tmp_path):
    return replace(Settings.from_env(),database_url=f"sqlite:///{tmp_path/'autotest.db'}",demo=True,engine_mode="real",queue_mode="local",case_delay_s=.08)

@pytest.fixture
def client(config):
    with TestClient(create_app(config)) as c:
        login(c)
        yield c

def test_auth_and_role_permissions(client):
    assert client.get(API+"/auth/me").json()["role"]=="admin"
    assert client.post(API+"/auth/login",json={"username":"admin","password":"wrong"}).status_code==401
    client.headers.clear()
    assert client.get(API+"/cases").status_code==401
    login(client,"developer")
    assert client.get(API+"/cases").status_code==200
    assert client.post(API+"/runs",json={"name":"blocked","device_id":"virtual-01","case_ids":["CAB-BT-001"]}).status_code==403
    assert client.get(API+"/audit").status_code==403

def test_project_isolation(client):
    p=client.post(API+"/projects",json={"name":"Secret test project"}).json()
    payload={"name":"Scoped test","module":"cockpit","script_ref":"CAB-BT-001","project_id":p["id"]}
    case=client.post(API+"/cases",json=payload)
    assert case.status_code==201,case.text
    cid=case.json()["id"]
    device=client.post(API+"/devices",json={"name":"private virtual","project_id":p["id"]})
    assert device.status_code==201,device.text
    login(client,"tester")
    assert client.get(API+"/cases/"+cid).status_code==403
    assert client.get(API+"/cases",params={"project_id":p["id"]}).json()["total"]==0
    assert client.get(API+"/telemetry",params={"device_id":device.json()["id"]}).status_code==403
    assert client.post(API+"/runs",json={"name":"blocked","device_id":device.json()["id"],"case_ids":[cid]}).status_code==403

def test_metadata_validation_and_versioning(client):
    payload={"name":"BT demo copy","module":"cockpit","script_ref":"unregistered-shell"}
    assert client.post(API+"/cases",json=payload).status_code==422
    payload["script_ref"]="CAB-BT-001"
    create=client.post(API+"/cases",json=payload)
    assert create.status_code==201,create.text
    cid=create.json()["id"]
    assert client.patch(API+"/cases/"+cid,json={"description":"updated"}).json()["version"]==2
    rev=client.get(API+"/cases/"+cid+"/versions").json()
    assert rev["total"]==2 and rev["items"][0]["version"]==2
    assert client.delete(API+"/cases/"+cid).status_code==204
    assert client.get(API+"/cases/"+cid).status_code==404

def test_real_execution_fault_recovery_reports_and_defect(client):
    assert client.get(API+"/engine/cases").json()["total"]>=30
    body={"name":"真实蓝牙测试","device_id":"virtual-01","case_ids":["CAB-BT-001"]}
    normal=client.post(API+"/runs",json=body,headers={"Idempotency-Key":"normal"}).json()
    duplicate=client.post(API+"/runs",json=body,headers={"Idempotency-Key":"normal"}).json()
    assert duplicate["id"]==normal["id"]
    assert client.post(API+"/runs",json=dict(body,name="conflict"),headers={"Idempotency-Key":"normal"}).status_code==409
    assert wait_terminal(client,normal["id"])["status"]=="passed"
    assert client.post(API+"/faults",json={"faults":["bluetooth_timeout"]}).status_code==200
    bad=client.post(API+"/runs",json=body).json()
    assert wait_terminal(client,bad["id"])["status"]=="failed"
    row=client.get(API+"/runs/"+bad["id"]+"/results").json()["items"][0]
    assert row["expected"] is True and row["actual"] is False and row["status"]=="failed"
    assert client.get(API+"/runs/"+bad["id"]+"/logs").json()["total"]>=1
    assert client.get(API+"/runs/"+bad["id"]+"/report").headers["content-type"].startswith("text/html")
    assert client.get(API+"/runs/"+bad["id"]+"/report?format=xlsx").content.startswith(b"PK")
    assert client.get(API+"/runs/"+bad["id"]+"/report?format=csv").status_code==200
    report=client.get(API+"/runs/"+bad["id"]+"/report?format=json").json()
    assert report["simulated"] and report["pass_rate"]==0
    d=client.post(API+"/defects",json={"title":"故障复现","severity":"high","run_id":bad["id"],"case_id":"CAB-BT-001"})
    assert d.status_code==201,d.text
    assert client.post(API+"/faults",json={"faults":[]}).status_code==200
    retry=client.post(API+"/runs/"+bad["id"]+"/retry").json()
    assert wait_terminal(client,retry["id"])["status"]=="passed"
    patch=client.patch(API+"/defects/"+d.json()["id"],json={"status":"resolved","retest_run_ids":[retry["id"]]})
    assert patch.status_code==200,patch.text
    dash=client.get(API+"/dashboard").json()
    assert dash["total_runs"]==3 and round(dash["pass_rate"],2)==66.67

def test_scheduling_cancel_and_restart(config):
    later=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
    with TestClient(create_app(config)) as c:
        login(c)
        rid=c.post(API+"/runs",json={"name":"later","device_id":"virtual-01","case_ids":["CAB-BT-001"],"scheduled_at":later}).json()["id"]
        assert c.get(API+"/runs/"+rid).json()["status"]=="queued"
    with TestClient(create_app(config)) as c:
        login(c)
        assert c.get(API+"/runs/"+rid).json()["status"]=="queued"
        assert c.post(API+"/runs/"+rid+"/cancel").json()["status"]=="cancelled"
        assert c.get(API+"/runs/"+rid).json()["status"]=="cancelled"

def test_csv_and_xlsx_case_export_import(client):
    x=client.get(API+"/cases/export?format=xlsx")
    assert x.status_code==200 and x.content.startswith(b"PK")
    data=b"name,module,priority,preconditions,steps,expected,script_ref,description\nImported,cockpit,high,,Connect,true,CAB-BT-001,Test\n"
    r=client.post(API+"/cases/import",files={"file":("cases.csv",data,"text/csv")})
    assert r.status_code==200,r.text
    assert r.json()["imported"]==1

def test_websocket_and_telemetry(config):
    with TestClient(create_app(config)) as c:
        token=login(c)
        run=c.post(API+"/runs",json={"name":"ws","device_id":"virtual-01","case_ids":["CAB-BT-001"]}).json()
        with c.websocket_connect(API+"/ws?token="+token+"&run_id="+run["id"]) as ws:
            ev=ws.receive_json()
            assert ev["type"] in {"run.progress","run.log","telemetry","alert"}
        sample=c.get(API+"/telemetry").json()
        assert sample["simulated"] and sample["device_id"]=="virtual-01"
        assert c.get(API+"/telemetry/history").json()["total"]>=1

def test_running_cancel_and_device_lock(config):
    cfg=replace(config,case_delay_s=.8)
    with TestClient(create_app(cfg)) as c:
        login(c)
        body={"name":"resource lock","device_id":"virtual-01","case_ids":["CAB-BT-001","CAB-BT-002"]}
        a=c.post(API+"/runs",json=body).json()
        b=c.post(API+"/runs",json=body).json()
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            if c.get(API+"/runs/"+a["id"]).json()["status"]=="running": break
            time.sleep(.03)
        assert c.get(API+"/runs/"+a["id"]).json()["status"]=="running"
        assert c.get(API+"/runs/"+b["id"]).json()["status"]=="queued"
        assert c.post(API+"/runs/"+a["id"]+"/cancel").status_code==200
        assert wait_terminal(c,a["id"])["status"]=="cancelled"
        assert wait_terminal(c,b["id"])["status"]=="passed"

def test_timeout_and_retry(client):
    # Two assertions with 0.08 sec delay would normally complete before 1s;
    # select enough registered cases to force the persisted timeout.
    ids=[x["id"] for x in client.get(API+"/engine/cases").json()["items"][:20]]
    body={"name":"deadline","device_id":"virtual-01","case_ids":ids,"timeout_s":1}
    rid=client.post(API+"/runs",json=body).json()["id"]
    assert wait_terminal(client,rid)["status"]=="error"
    device=client.get(API+"/devices").json()["items"][0]
    assert device["status"]=="online" and device["active_run_id"] is None

def test_user_admin_and_project_membership(client):
    project=client.post(API+"/projects",json={"name":"Other"}).json()
    new=client.post(API+"/users",json={"username":"qa.custom","display_name":"QA","role":"tester","password":"strongpassword123","project_ids":[project["id"]]})
    assert new.status_code==201,new.text
    assert "password_hash" not in new.json()
    assert client.get(API+"/users").json()["total"]==4
    token=client.post(API+"/auth/login",json={"username":"qa.custom","password":"strongpassword123"}).json()["access_token"]
    client.headers["Authorization"]="Bearer "+token
    assert [p["id"] for p in client.get(API+"/projects").json()["items"]]==[project["id"]]
    assert client.get(API+"/cases").json()["total"]==0
    assert client.get(API+"/users").status_code==403

def test_compare_runs_and_invalid_import(client):
    ids=[]
    for faults in ([],["bluetooth_timeout"]):
        response=client.post(API+"/runs",json={"name":"compare","device_id":"virtual-01","case_ids":["CAB-BT-001"],"faults":faults})
        assert response.status_code==201,response.text
        rid=response.json()["id"];ids.append(rid);wait_terminal(client,rid)
    compare=client.get(API+"/reports/compare",params={"left_run_id":ids[0],"right_run_id":ids[1]})
    assert compare.status_code==200 and compare.json()["regressions"]==1
    malformed=client.post(API+"/cases/import",files={"file":("bad.xlsx",b"invalid","application/octet-stream")})
    assert malformed.status_code==422
