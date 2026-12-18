from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import uuid4
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.models.entities import Base
from pathlib import Path
from alembic import command
from alembic.config import Config

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00","Z")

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
        """Upgrade fresh, migrated, and known v0.1 create_all schema.
        Reject ambiguous unmanaged schemas rather than overwriting them.
        """
        cfg=Config(str(Path(__file__).resolve().parents[2]/"alembic.ini"))
        new_columns={"runs":{"request_fingerprint"},"results":{"script_ref","assertion_revision","case_version"},
                     "defects":{"resolution_method","resolution_reason","resolved_by","resolved_at"}}
        with self.engine.begin() as conn:
            cfg.attributes["connection"]=conn
            inspector=inspect(conn); names=set(inspector.get_table_names())
            if "alembic_version" not in names and names:
                expected=set(Base.metadata.tables)
                cols={t:{c["name"] for c in inspector.get_columns(t)} for t in names if t in expected}
                known=names==expected and all(cols[t]=={c.name for c in Base.metadata.tables[t].columns}-new_columns.get(t,set()) for t in expected)
                if not known: raise RuntimeError("Unrecognized unversioned AutoTest schema; back up and migrate explicitly")
                command.stamp(cfg,"68d40025e07b")
            command.upgrade(cfg,"head")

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
