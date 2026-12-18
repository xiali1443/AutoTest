from __future__ import annotations
from sqlalchemy import select
from app.models.entities import User, Membership, Project, Case, CaseRevision, Device
from app.repositories.database import now,serialize
from app.core.security import hash_password

DEMO_USERS=[("admin","管理员","admin123"),("tester","测试工程师","tester123"),("developer","开发工程师","developer123")]

def seed_demo(db,adapter):
    catalogue=adapter.catalogue()
    with db.session() as s:
        if not s.get(Project,"demo-project"):
            s.add(Project(id="demo-project",name="智能座舱与整车回归",description="教学虚拟车辆自动化测试项目（演示数据）",versions=["v1.0.0-demo"],modules=sorted({c["module"] for c in catalogue}),created_at=now()))
            s.flush()
        for username,label,password in DEMO_USERS:
            if not s.get(User,username):
                s.add(User(id=username,username=username,display_name=label,role=username,password_hash=hash_password(password)))
                s.flush()
            if not s.get(Membership,(username,"demo-project")):
                s.add(Membership(user_id=username,project_id="demo-project"))
        if not s.get(Device,"virtual-01"):
            s.add(Device(id="virtual-01",project_id="demo-project",name="虚拟测试车 #01",kind="virtual",status="online",heartbeat_at=now(),faults=[]))
        for c in catalogue:
            if not s.get(Case,c["id"]):
                row=Case(id=c["id"],project_id="demo-project",name=c["name"],module=c["module"],priority=c.get("priority","medium"),description=c.get("description",""),preconditions=c.get("preconditions",""),steps=c.get("steps",[]),expected=c.get("expected",""),script_ref=c["id"],created_at=now(),updated_at=now(),version=1,active=True)
                s.add(row); s.flush()
                s.add(CaseRevision(case_id=row.id,version=1,snapshot=serialize(row),changed_at=now()))
