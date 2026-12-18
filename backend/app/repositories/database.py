from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.models.entities import Base

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")

def make_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:20]}"

class Database:
    def __init__(self,url: str):
        args={}
        if url.startswith("sqlite"):
            args["connect_args"]={"check_same_thread":False,"timeout":20}
            if url.endswith(":memory:"):
                args["poolclass"]=StaticPool
        self.engine=create_engine(url, pool_pre_ping=True, **args)
        if url.startswith("sqlite"):
            @event.listens_for(self.engine,"connect")
            def sqlite_config(conn, _):
                cur=conn.cursor()
                cur.execute("PRAGMA foreign_keys=ON")
                cur.execute("PRAGMA busy_timeout=20000")
                cur.execute("PRAGMA journal_mode=WAL")
                cur.close()
        self.factory=sessionmaker(self.engine,expire_on_commit=False)

    def initialize(self):
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self):
        s=self.factory()
        try:
            yield s
            s.commit()
        except BaseException:
            s.rollback()
            raise
        finally:
            s.close()

def serialize(obj, exclude=()):
    return {c.key:getattr(obj,c.key) for c in obj.__table__.columns if c.key not in exclude}
