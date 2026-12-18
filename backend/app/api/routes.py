from __future__ import annotations
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from io import BytesIO, StringIO
import csv
import html
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Query, Header, UploadFile, File
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_, update, delete
from sqlalchemy.exc import IntegrityError
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from app.api.dependencies import (db_session,current_user,require_role,check_project,scope,owned,audit,paginate,list_page,project_ids,user_view)
from app.core.security import verify_password,issue_token,hash_password
from app.integrations.engine_adapter import FAULTS
from app.models.entities import *
from app.repositories.database import now,make_id,serialize
from app.schemas.requests import *
from app.services.scheduler import run_view,TERMINAL

router=APIRouter()
DB=Annotated[Session,Depends(db_session)]
Auth=Annotated[User,Depends(current_user)]
Page=Annotated[int,Query(ge=1)]
Size=Annotated[int,Query(ge=1,le=200)]
def utcstr(dt):
    if dt is None: return None
    if dt.tzinfo is None: raise HTTPException(422,"时间必须包含时区")
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")

@router.get("/health")
def health(request:Request):
    try: count=len(request.app.state.adapter.catalogue()); ready=True
    except Exception: count=0; ready=False
    return {"status":"ok","engine_ready":ready,"registered_cases":count,"simulated":True,"adapter":request.app.state.settings.engine_mode,"demo":request.app.state.settings.demo}

@router.post("/auth/login")
def login(body:Login,request:Request,s:DB):
    user=s.scalar(select(User).where(User.username==body.username))
    if not user or not verify_password(body.password,user.password_hash): raise HTTPException(401,"用户名或密码错误")
    audit(s,user,"auth.login",user.id)
    return {"access_token":issue_token(user.id,request.app.state.settings.jwt_secret),"token_type":"bearer","user":user_view(user)}

@router.get("/auth/me")
def me(user:Auth): return user_view(user)

@router.get("/projects")
def projects(s:DB,user:Auth,page:Page=1,page_size:Size=20):
    stmt=select(Project).order_by(Project.name)
    ids=project_ids(s,user)
    if ids is not None: stmt=stmt.where(Project.id.in_(ids))
    return paginate(s,stmt,page,page_size)
@router.post("/projects",status_code=201)
def create_project(body:ProjectCreate,s:DB,user:Auth):
    require_role(user,"admin")
    pid=make_id("project")
    members=body.member_ids
    if any(not s.get(User,uid) for uid in members): raise HTTPException(422,"成员不存在")
    project=Project(id=pid,**body.model_dump(exclude={"member_ids"}),created_at=now())
    s.add(project);s.flush()
    for uid in set(members): s.add(Membership(user_id=uid,project_id=pid))
    audit(s,user,"project.create",pid)
    return serialize(project)

@router.patch("/projects/{project_id}")
def update_project(project_id:str,body:ProjectUpdate,s:DB,user:Auth):
    require_role(user,"admin")
    p=s.get(Project,project_id)
    if not p: raise HTTPException(404,"项目不存在")
    data=body.model_dump(exclude_unset=True,exclude_none=True)
    members=data.pop("member_ids",None)
    if members is not None:
        if any(not s.get(User,uid) for uid in members): raise HTTPException(422,"成员不存在")
        s.execute(delete(Membership).where(Membership.project_id==p.id))
        for uid in set(members): s.add(Membership(user_id=uid,project_id=p.id))
    for k,v in data.items(): setattr(p,k,v)
    audit(s,user,"project.update",p.id)
    return serialize(p)

@router.get("/users")
def users(s:DB,user:Auth,page:Page=1,page_size:Size=20):
    require_role(user,"admin")
    return paginate(s,select(User).order_by(User.username),page,page_size,user_view)

@router.post("/users",status_code=201)
def create_user(body:UserCreate,s:DB,user:Auth):
    require_role(user,"admin")
    if s.scalar(select(User.id).where(User.username==body.username)): raise HTTPException(409,"用户名已存在")
    if any(not s.get(Project,pid) for pid in body.project_ids): raise HTTPException(422,"项目不存在")
    u=User(id=make_id("user"),username=body.username,display_name=body.display_name,role=body.role,password_hash=hash_password(body.password))
    s.add(u);s.flush()
    for pid in set(body.project_ids): s.add(Membership(user_id=u.id,project_id=pid))
    audit(s,user,"user.create",u.id,{"role":u.role})
    return user_view(u)

@router.get("/engine/cases")
def engine_cases(request:Request,user:Auth,page:Page=1,page_size:Size=100):
    return list_page(request.app.state.adapter.catalogue(),page,page_size)

def case_view(c): return serialize(c,("active",))
def store_case(s,user,payload,adapter):
    require_role(user,"admin","tester")
    if not s.get(Project,payload.project_id): raise HTTPException(404,"项目不存在")
    check_project(s,user,payload.project_id)
    if payload.script_ref not in adapter.registered(): raise HTTPException(422,"只能引用已注册测试脚本")
    cid=make_id("case")
    c=Case(id=cid,**payload.model_dump(),version=1,active=True,created_at=now(),updated_at=now())
    s.add(c);s.flush()
    s.add(CaseRevision(case_id=cid,version=1,snapshot=case_view(c),changed_at=now()))
    audit(s,user,"case.create",cid)
    return case_view(c)

@router.get("/cases")
def get_cases(s:DB,user:Auth,page:Page=1,page_size:Size=20,module:str|None=None,priority:str|None=None,keyword:str|None=None,search:str|None=None,project_id:str|None=None):
    stmt=scope(select(Case).where(Case.active.is_(True)),Case,s,user)
    if module: stmt=stmt.where(Case.module==module)
    if priority: stmt=stmt.where(Case.priority==priority)
    if project_id: stmt=stmt.where(Case.project_id==project_id)
    q=keyword or search
    if q: stmt=stmt.where(or_(Case.name.contains(q,autoescape=True),Case.id.contains(q,autoescape=True)))
    return paginate(s,stmt.order_by(Case.created_at.desc(),Case.id),page,page_size,case_view)
@router.post("/cases",status_code=201)
def create_case(body:CaseCreate,request:Request,s:DB,user:Auth): return store_case(s,user,body,request.app.state.adapter)

# Literal paths precede /cases/{case_id}.
CASE_COLUMNS=("name","module","priority","preconditions","steps","expected","script_ref","description")
def excel_safe(v):
    # Prevent spreadsheet formula injection; preserve JSON primitives.
    if isinstance(v,(dict,list)): v=json.dumps(v,ensure_ascii=False)
    if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")): return "'"+v
    if v is None: return ""
    return v
def csv_response(columns,rows,filename):
    out=StringIO()
    writer=csv.writer(out);writer.writerow(columns)
    for r in rows: writer.writerow([excel_safe(r.get(c)) for c in columns])
    return Response(("\ufeff"+out.getvalue()).encode("utf-8"),media_type="text/csv; charset=utf-8",headers={"Content-Disposition":f'attachment; filename="{filename}.csv"'})
def xlsx_response(columns,rows,filename):
    wb=Workbook(); ws=wb.active; ws.title="AutoTest"; ws.append(columns)
    for r in rows: ws.append([excel_safe(r.get(c)) for c in columns])
    ws.freeze_panes="A2";ws.auto_filter.ref=ws.dimensions
    fp=BytesIO();wb.save(fp)
    return Response(fp.getvalue(),media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",headers={"Content-Disposition":f'attachment; filename="{filename}.xlsx"'})
@router.get("/cases/export")
def export_cases(s:DB,user:Auth,format:Literal["xlsx","csv"]="xlsx"):
    rows=[case_view(c) for c in s.scalars(scope(select(Case).where(Case.active.is_(True)),Case,s,user).order_by(Case.id))]
    return xlsx_response(CASE_COLUMNS,rows,"autotest-cases") if format=="xlsx" else csv_response(CASE_COLUMNS,rows,"autotest-cases")
@router.post("/cases/import")
async def import_cases(request:Request,s:DB,user:Auth,file:UploadFile=File(...),project_id:str="demo-project"):
    require_role(user,"admin","tester")
    content=await file.read(2_000_001)
    if len(content)>2_000_000: raise HTTPException(413,"文件过大（2 MB 限制）")
    try:
        if (file.filename or "").lower().endswith(".csv"):
            rows=list(csv.DictReader(StringIO(content.decode("utf-8-sig"))))
        else:
            # Reject unusually large expanded spreadsheets before parsing.
            from zipfile import ZipFile
            with ZipFile(BytesIO(content)) as z:
                if sum(i.file_size for i in z.infolist())>10_000_000: raise ValueError("工作簿解压后过大")
            wb=load_workbook(BytesIO(content),read_only=True,data_only=True,keep_links=False)
            it=wb.active.values; columns=next(it)
            rows=[]
            for row in it:
                if len(rows)>=500: raise ValueError("导入最多500行")
                rows.append(dict(zip(columns,row)))
            wb.close()
        if len(rows)>500: raise ValueError("导入最多500行")
        accepted=[]
        for row in rows:
            if not any(row.values()): continue
            clean={k:row[k] for k in CASE_COLUMNS if k in row and row[k] is not None}
            steps=clean.get("steps",[])
            if isinstance(steps,str):
                try: steps=json.loads(steps)
                except ValueError: steps=steps.splitlines()
                if not isinstance(steps,list): steps=[str(steps)]
            clean["steps"]=steps
            accepted.append(CaseCreate(project_id=project_id,**clean))
    except Exception as err:
        raise HTTPException(422,f"导入格式无效: {type(err).__name__}") from None
    result=[store_case(s,user,p,request.app.state.adapter) for p in accepted]
    return {"imported":len(result),"items":result}

@router.get("/cases/{case_id}")
def get_case(case_id:str,s:DB,user:Auth):
    c=owned(s,Case,case_id,user)
    if not c.active: raise HTTPException(404,"用例已删除")
    return case_view(c)
@router.patch("/cases/{case_id}")
def update_case(case_id:str,body:CaseUpdate,request:Request,s:DB,user:Auth):
    require_role(user,"admin","tester")
    c=owned(s,Case,case_id,user)
    if not c.active: raise HTTPException(404,"用例已删除")
    payload=body.model_dump(exclude_unset=True,exclude_none=True)
    if "script_ref" in payload and payload["script_ref"] not in request.app.state.adapter.registered(): raise HTTPException(422,"只能引用已注册测试脚本")
    for k,v in payload.items(): setattr(c,k,v)
    c.updated_at=now(); c.version+=1
    s.add(CaseRevision(case_id=c.id,version=c.version,snapshot=case_view(c),changed_at=now()))
    audit(s,user,"case.update",c.id,{"fields":list(payload)})
    return case_view(c)
@router.delete("/cases/{case_id}",status_code=204)
def delete_case(case_id:str,s:DB,user:Auth):
    require_role(user,"admin","tester")
    c=owned(s,Case,case_id,user);c.active=False;c.updated_at=now()
    audit(s,user,"case.delete",c.id)
    return Response(status_code=204)
@router.get("/cases/{case_id}/versions")
def versions(case_id:str,s:DB,user:Auth,page:Page=1,page_size:Size=20):
    owned(s,Case,case_id,user)
    return paginate(s,select(CaseRevision).where(CaseRevision.case_id==case_id).order_by(CaseRevision.version.desc()),page,page_size)

@router.get("/devices")
def devices(s:DB,user:Auth,page:Page=1,page_size:Size=20):
    return paginate(s,scope(select(Device).order_by(Device.id),Device,s,user),page,page_size)
@router.post("/devices",status_code=201)
def new_device(body:DeviceCreate,s:DB,user:Auth):
    require_role(user,"admin");check_project(s,user,body.project_id)
    if not s.get(Project,body.project_id): raise HTTPException(404,"项目不存在")
    d=Device(id=make_id("virtual"),project_id=body.project_id,name=body.name,kind="virtual",status="online",heartbeat_at=now(),faults=[])
    s.add(d);s.flush();audit(s,user,"device.create",d.id)
    return serialize(d)
@router.get("/devices/{device_id}/reservations")
def reservations(device_id:str,s:DB,user:Auth,page:Page=1,page_size:Size=20):
    owned(s,Device,device_id,user)
    return paginate(s,select(Reservation).where(Reservation.device_id==device_id).order_by(Reservation.starts_at),page,page_size)
@router.post("/devices/{device_id}/reservations",status_code=201)
def reserve_device(device_id:str,body:ReservationCreate,s:DB,user:Auth):
    require_role(user,"admin","tester")
    owned(s,Device,device_id,user)
    start,end=utcstr(body.starts_at),utcstr(body.ends_at)
    if start>=end or start<now(): raise HTTPException(422,"预约必须在未来且结束大于开始")
    if s.scalar(select(Reservation.id).where(Reservation.device_id==device_id,Reservation.starts_at<end,Reservation.ends_at>start)): raise HTTPException(409,"预约时间冲突")
    r=Reservation(id=make_id("reservation"),device_id=device_id,user_id=user.id,starts_at=start,ends_at=end)
    s.add(r);s.flush();audit(s,user,"device.reserve",device_id)
    return serialize(r)

@router.get("/runs")
def get_runs(s:DB,user:Auth,page:Page=1,page_size:Size=20,status:str|None=None):
    stmt=scope(select(Run),Run,s,user)
    if status: stmt=stmt.where(Run.status==status)
    return paginate(s,stmt.order_by(Run.created_at.desc()),page,page_size,run_view)
def store_run(body,request,s,user,idempotency=None,retry_of=None,original=None):
    require_role(user,"admin","tester")
    if idempotency and len(idempotency)>120: raise HTTPException(422,"幂等键过长")
    d=owned(s,Device,body.device_id,user)
    if d.status=="offline": raise HTTPException(409,"虚拟设备离线，请清除故障")
    case_ids=list(dict.fromkeys(body.case_ids))
    if len(case_ids)!=len(body.case_ids): raise HTTPException(422,"不能重复选择同一用例")
    faults=sorted(set(body.faults if body.faults is not None else d.faults))
    if idempotency:
        existing=s.scalar(select(Run).where(Run.creator_id==user.id,Run.idempotency_key==idempotency))
        if existing:
            if (existing.name,existing.device_id,existing.case_ids,sorted(existing.faults),existing.scheduled_at,existing.timeout_s)!=(body.name,body.device_id,case_ids,faults,utcstr(body.scheduled_at),body.timeout_s):
                raise HTTPException(409,"同一幂等键对应不同请求")
            return run_view(existing)
    registered=request.app.state.adapter.registered()
    snapshots=[]
    for cid in case_ids:
        case=owned(s,Case,cid,user)
        if not case.active: raise HTTPException(422,"不能执行已删除用例")
        if case.project_id!=d.project_id: raise HTTPException(422,"设备和用例必须属于同一项目")
        if case.script_ref not in registered: raise HTTPException(422,"用例未关联已注册脚本")
        snapshots.append(case_view(case))
    r=Run(id=make_id("run"),project_id=d.project_id,name=body.name,device_id=d.id,creator_id=user.id,case_ids=case_ids,
          snapshots=snapshots,faults=faults,status="queued",progress=0,total=len(case_ids),passed=0,failed=0,
          cancel_requested=False,created_at=now(),scheduled_at=utcstr(body.scheduled_at),timeout_s=body.timeout_s,retry_of=retry_of,idempotency_key=idempotency)
    s.add(r)
    try: s.flush()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409,"幂等请求已存在")
    audit(s,user,"run.create",r.id)
    # Commit before notifying worker.
    value=run_view(r);s.commit()
    request.app.state.scheduler.wake()
    return value
@router.post("/runs",status_code=201)
def new_run(body:RunCreate,request:Request,s:DB,user:Auth,idempotency_key:str|None=Header(default=None)):
    return store_run(body,request,s,user,idempotency_key)
@router.get("/runs/{run_id}")
def get_run(run_id:str,s:DB,user:Auth): return run_view(owned(s,Run,run_id,user))
@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id:str,request:Request,s:DB,user:Auth):
    require_role(user,"admin","tester")
    r=owned(s,Run,run_id,user)
    if r.status in TERMINAL: return run_view(r)
    # Conditional write prevents cancellation racing with atomic queue claim.
    changed=s.execute(update(Run).where(Run.id==run_id,Run.status=="queued").values(cancel_requested=True,status="cancelled",finished_at=now()))
    if changed.rowcount==0:
        s.execute(update(Run).where(Run.id==run_id,Run.status=="running").values(cancel_requested=True))
    s.refresh(r)
    audit(s,user,"run.cancel",r.id)
    result=run_view(r);s.commit()
    request.app.state.scheduler.cancel_local(run_id)
    request.app.state.bus.publish("run.progress",result,r.project_id,run_id)
    return result
@router.post("/runs/{run_id}/retry",status_code=201)
def retry_run(run_id:str,request:Request,s:DB,user:Auth):
    require_role(user,"admin","tester")
    r=owned(s,Run,run_id,user)
    if r.status not in TERMINAL: raise HTTPException(409,"任务尚未结束")
    # Retest with current device fault configuration, not obsolete injected faults.
    return store_run(RunCreate(name=r.name[:170]+" · 重试",device_id=r.device_id,case_ids=r.case_ids,timeout_s=r.timeout_s),request,s,user,retry_of=r.id)
@router.get("/runs/{run_id}/results")
def results(run_id:str,s:DB,user:Auth,page:Page=1,page_size:Size=100):
    owned(s,Run,run_id,user)
    return paginate(s,select(Result).where(Result.run_id==run_id).order_by(Result.id),page,page_size,lambda r:serialize(r,("id",)))
@router.get("/runs/{run_id}/logs")
def logs(run_id:str,s:DB,user:Auth,page:Page=1,page_size:Size=100):
    owned(s,Run,run_id,user)
    return paginate(s,select(RunLog).where(RunLog.run_id==run_id).order_by(RunLog.id),page,page_size)
REPORT_COLUMNS=("case_id","case_name","module","status","expected","actual","error_message","duration_ms","started_at","finished_at")
@router.get("/runs/{run_id}/report")
def report(run_id:str,s:DB,user:Auth,format:Literal["html","json","csv","xlsx"]="html"):
    r=owned(s,Run,run_id,user)
    rows=[serialize(x,("id",)) for x in s.scalars(select(Result).where(Result.run_id==run_id).order_by(Result.id))]
    modules=defaultdict(lambda:{"total":0,"passed":0,"failed":0})
    for row in rows:
        m=modules[row["module"]];m["total"]+=1;m["passed"]+=int(row["status"]=="passed");m["failed"]+=int(row["status"] in {"failed","error"})
    summary={"run":run_view(r),"results":rows,"simulated":True,"pass_rate":round(r.passed/max(1,r.passed+r.failed)*100,2),
             "duration_ms":round(sum(row["duration_ms"] for row in rows),2),
             "modules":[dict(module=m,**v) for m,v in modules.items()],
             "failure_reasons":[{"case_id":row["case_id"],"error_message":row["error_message"]} for row in rows if row["status"] in {"failed","error"}]}
    if format=="json": return summary
    if format=="csv": return csv_response(REPORT_COLUMNS,rows,run_id)
    if format=="xlsx": return xlsx_response(REPORT_COLUMNS,rows,run_id)
    def esc(v): return html.escape(str(v if v is not None else ""),quote=True)
    table="".join("<tr>"+"".join(f"<td>{esc(row.get(col))}</td>" for col in REPORT_COLUMNS)+"</tr>" for row in rows)
    content=f"""<!doctype html><html lang='zh-CN'><meta charset='utf-8'><title>AutoTest 报告</title>
    <style>body{{font:15px system-ui;margin:40px;color:#172133;background:#f6f8fb}}table{{border-collapse:collapse;background:white;width:100%}}td,th{{border-bottom:1px solid #dbe1eb;padding:10px;text-align:left;word-break:break-word}}th{{background:#e8edf4}}.badge{{background:#173b65;color:white;padding:6px 12px;border-radius:8px}}</style>
    <h1>AutoTest 测试报告 <span class='badge'>虚拟仿真</span></h1><h2>{esc(r.name)} / {esc(r.status)}</h2>
    <p>任务 {esc(r.id)} | 总计 {r.total} | 通过 {r.passed} | 失败/错误 {r.failed} | 通过率 {summary['pass_rate']}%</p>
    <p>开始 {esc(r.started_at)} · 结束 {esc(r.finished_at)}</p>
    <table><thead><tr>{''.join(f'<th>{col}</th>' for col in REPORT_COLUMNS)}</tr></thead><tbody>{table}</tbody></table></html>"""
    return Response(content,media_type="text/html; charset=utf-8",headers={"Content-Disposition":f'attachment; filename="{run_id}.html"'})

@router.get("/reports/compare")
def compare_reports(left_run_id:str,right_run_id:str,s:DB,user:Auth):
    left=owned(s,Run,left_run_id,user);right=owned(s,Run,right_run_id,user)
    left_rows={r.case_id:serialize(r,("id",)) for r in s.scalars(select(Result).where(Result.run_id==left.id))}
    right_rows={r.case_id:serialize(r,("id",)) for r in s.scalars(select(Result).where(Result.run_id==right.id))}
    def classify(a,b):
        if a is None: return "added"
        if b is None: return "removed"
        if a["status"]=="passed" and b["status"]!="passed": return "regression"
        if a["status"]!="passed" and b["status"]=="passed": return "fixed"
        return "unchanged" if a["status"]==b["status"] else "changed"
    items=[]
    for cid in sorted(set(left_rows)|set(right_rows)):
        a=left_rows.get(cid);b=right_rows.get(cid)
        items.append({"case_id":cid,"left":a,"right":b,"change":classify(a,b)})
    return {"left":run_view(left),"right":run_view(right),"items":items,"regressions":sum(x["change"]=="regression" for x in items),"fixed":sum(x["change"]=="fixed" for x in items)}

@router.get("/faults")
def get_faults(s:DB,user:Auth,device_id:str="virtual-01"):
    return {"faults":owned(s,Device,device_id,user).faults}
@router.post("/faults")
def set_faults(body:FaultUpdate,request:Request,s:DB,user:Auth):
    require_role(user,"admin","tester")
    d=owned(s,Device,body.device_id,user)
    if d.active_run_id: raise HTTPException(409,"任务执行期间不能修改设备故障")
    d.faults=sorted(set(body.faults))
    d.status="offline" if "device_offline" in d.faults else "online"
    audit(s,user,"device.faults",d.id,{"faults":d.faults})
    return {"faults":d.faults}
@router.get("/telemetry")
def telemetry(request:Request,s:DB,user:Auth,device_id:str="virtual-01"):
    d=owned(s,Device,device_id,user)
    sample=s.scalar(select(TelemetrySample).where(TelemetrySample.device_id==d.id).order_by(TelemetrySample.id.desc()).limit(1))
    if sample: return sample.payload
    engine=request.app.state.adapter.create(d.id)
    try:
        for fault in d.faults: engine.inject_fault(fault)
        return dict(engine.get_vehicle_state(),device_id=d.id,simulated=True,adapter=request.app.state.settings.engine_mode)
    finally:
        if hasattr(engine,"close"): engine.close()
@router.get("/telemetry/history")
def telemetry_history(s:DB,user:Auth,device_id:str="virtual-01",page:Page=1,page_size:Size=60):
    owned(s,Device,device_id,user)
    return paginate(s,select(TelemetrySample).where(TelemetrySample.device_id==device_id).order_by(TelemetrySample.id.desc()),page,page_size,lambda x:x.payload)

@router.get("/defects")
def defects(s:DB,user:Auth,page:Page=1,page_size:Size=20,status:str|None=None):
    stmt=scope(select(Defect),Defect,s,user)
    if status: stmt=stmt.where(Defect.status==status)
    return paginate(s,stmt.order_by(Defect.updated_at.desc()),page,page_size)
@router.post("/defects",status_code=201)
def create_defect(body:DefectCreate,s:DB,user:Auth):
    require_role(user,"admin","tester","developer")
    data=body.model_dump()
    if body.run_id:
        r=owned(s,Run,body.run_id,user); data["project_id"]=r.project_id
        if body.case_id and body.case_id not in r.case_ids: raise HTTPException(422,"任务未包含关联用例")
    elif body.case_id:
        c=owned(s,Case,body.case_id,user);data["project_id"]=c.project_id
    if not s.get(Project,data["project_id"]): raise HTTPException(404,"项目不存在")
    check_project(s,user,data["project_id"])
    d=Defect(id=make_id("defect"),**data,retest_run_ids=[],created_at=now(),updated_at=now())
    s.add(d);s.flush();audit(s,user,"defect.create",d.id)
    return serialize(d)
@router.get("/defects/{defect_id}")
def get_defect(defect_id:str,s:DB,user:Auth): return serialize(owned(s,Defect,defect_id,user))
@router.patch("/defects/{defect_id}")
def update_defect(defect_id:str,body:DefectUpdate,s:DB,user:Auth):
    d=owned(s,Defect,defect_id,user)
    data=body.model_dump(exclude_unset=True,exclude_none=True)
    transitions={"open":{"in_progress","resolved","closed"},"in_progress":{"open","resolved","closed"},"resolved":{"open","closed","in_progress"},"closed":{"open"}}
    if "status" in data and data["status"]!=d.status and data["status"] not in transitions[d.status]:
        raise HTTPException(409,"缺陷状态流转无效")
    for rid in data.get("retest_run_ids",[]):
        r=owned(s,Run,rid,user)
        if r.project_id!=d.project_id: raise HTTPException(422,"复测任务必须属于同一项目")
    for k,v in data.items(): setattr(d,k,v)
    d.updated_at=now();audit(s,user,"defect.update",d.id,{"fields":list(data)})
    return serialize(d)

@router.get("/dashboard")
def dashboard(s:DB,user:Auth):
    runs=s.scalars(scope(select(Run),Run,s,user).order_by(Run.created_at.desc())).all()
    ids=[r.id for r in runs]
    rr=s.scalars(select(Result).where(Result.run_id.in_(ids))).all() if ids else []
    passed=sum(r.status=="passed" for r in rr); failed=sum(r.status in {"failed","error"} for r in rr)
    today=datetime.now(timezone.utc).date()
    trend={(today-timedelta(days=i)).isoformat():{"date":(today-timedelta(days=i)).isoformat(),"total":0,"passed":0,"failed":0} for i in reversed(range(7))}
    for r in runs:
        day=r.created_at[:10]
        if day in trend:
            trend[day]["total"]+=1
            trend[day]["passed"]+=int(r.status=="passed")
            trend[day]["failed"]+=int(r.status in {"failed","error"})
    modules=defaultdict(lambda:{"total":0,"passed":0,"failed":0})
    for r in rr:
        m=modules[r.module];m["total"]+=1;m["passed"]+=int(r.status=="passed");m["failed"]+=int(r.status in {"failed","error"})
    devices=s.scalars(scope(select(Device),Device,s,user)).all()
    defects=s.scalars(scope(select(Defect),Defect,s,user)).all()
    return {"total_runs":len(runs),"pass_rate":round(100*passed/max(1,passed+failed),2),"online_devices":sum(d.status!="offline" for d in devices),
            "open_defects":sum(d.status in {"open","in_progress"} for d in defects),"trend":list(trend.values()),
            "modules":[dict(module=m,**v) for m,v in sorted(modules.items())],"recent_runs":[run_view(r) for r in runs[:8]],
            "device_utilization":round(100*sum(d.status=="busy" for d in devices)/max(1,len(devices)),2)}

@router.get("/audit")
def audit_log(s:DB,user:Auth,page:Page=1,page_size:Size=20):
    require_role(user,"admin")
    return paginate(s,select(Audit).order_by(Audit.id.desc()),page,page_size)
