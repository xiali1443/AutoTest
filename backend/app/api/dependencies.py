from __future__ import annotations
from fastapi import Request, Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.models.entities import User, Membership, Audit
from app.repositories.database import serialize, now
from app.core.security import decode_token
import jwt

bearer=HTTPBearer(auto_error=False)
def db_session(request: Request):
    with request.app.state.db.session() as s: yield s

def current_user(request: Request, creds:HTTPAuthorizationCredentials|None=Depends(bearer),s:Session=Depends(db_session)):
    if not creds: raise HTTPException(401,"需要登录",headers={"WWW-Authenticate":"Bearer"})
    try: uid=decode_token(creds.credentials,request.app.state.settings.jwt_secret)
    except jwt.PyJWTError: raise HTTPException(401,"密钥无效或已过期",headers={"WWW-Authenticate":"Bearer"})
    u=s.get(User,uid)
    if not u: raise HTTPException(401,"用户不存在")
    return u

def user_view(user): return serialize(user,("password_hash",))

def require_role(user,*roles):
    if user.role not in roles: raise HTTPException(403,"没有操作权限")

def project_ids(s,user):
    if user.role=="admin": return None
    return list(s.scalars(select(Membership.project_id).where(Membership.user_id==user.id)).all())

def scope(stmt,model,s,user):
    ids=project_ids(s,user)
    return stmt.where(model.project_id.in_(ids)) if ids is not None else stmt

def check_project(s,user,project_id):
    ids=project_ids(s,user)
    if ids is not None and project_id not in ids: raise HTTPException(403,"项目访问权限不足")

def owned(s,model,uid,user):
    item=s.get(model,uid)
    if not item: raise HTTPException(404,"资源不存在")
    check_project(s,user,item.project_id)
    return item

def audit(s,user,action,entity_id,details=None):
    s.add(Audit(user_id=user.id,action=action,entity_id=entity_id,timestamp=now(),details=details or {}))

def paginate(s,stmt,page,page_size,view=serialize):
    total=s.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows=s.scalars(stmt.offset((page-1)*page_size).limit(page_size)).all()
    return {"items":[view(r) for r in rows],"total":total,"page":page,"page_size":page_size}

def list_page(items,page,page_size):
    return {"items":items[(page-1)*page_size:page*page_size],"total":len(items),"page":page,"page_size":page_size}
