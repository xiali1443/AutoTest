from __future__ import annotations
from typing import Any
from sqlalchemy import String, Text, JSON, Integer, Float, ForeignKey, Boolean, UniqueConstraint, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__="users"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(24))
    password_hash: Mapped[str] = mapped_column(String(256))

class Project(Base):
    __tablename__="projects"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    versions: Mapped[list] = mapped_column(JSON, default=list)
    modules: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[str] = mapped_column(String(40))

class Membership(Base):
    __tablename__="memberships"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)

class Case(Base):
    __tablename__="cases"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    module: Mapped[str] = mapped_column(String(80), index=True)
    priority: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text, default="")
    preconditions: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list] = mapped_column(JSON, default=list)
    expected: Mapped[Any] = mapped_column(JSON, nullable=False)
    script_ref: Mapped[str] = mapped_column(String(100))
    version: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40))

class CaseRevision(Base):
    __tablename__="case_revisions"
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    changed_at: Mapped[str] = mapped_column(String(40))

class Device(Base):
    __tablename__="devices"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(32), default="virtual")
    status: Mapped[str] = mapped_column(String(20), default="online")
    heartbeat_at: Mapped[str] = mapped_column(String(40))
    faults: Mapped[list] = mapped_column(JSON, default=list)
    active_run_id: Mapped[str|None] = mapped_column(String(64), nullable=True)

class Reservation(Base):
    __tablename__="reservations"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    starts_at: Mapped[str] = mapped_column(String(40))
    ends_at: Mapped[str] = mapped_column(String(40))

class Run(Base):
    __tablename__="runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), index=True)
    creator_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    case_ids: Mapped[list] = mapped_column(JSON)
    snapshots: Mapped[list] = mapped_column(JSON)
    faults: Mapped[list] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), index=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[str] = mapped_column(String(40))
    started_at: Mapped[str|None] = mapped_column(String(40), nullable=True)
    finished_at: Mapped[str|None] = mapped_column(String(40), nullable=True)
    scheduled_at: Mapped[str|None] = mapped_column(String(40), nullable=True)
    timeout_s: Mapped[int] = mapped_column(Integer, default=120)
    retry_of: Mapped[str|None] = mapped_column(ForeignKey("runs.id"), nullable=True)
    idempotency_key: Mapped[str|None] = mapped_column(String(120), nullable=True)
    request_fingerprint: Mapped[str|None] = mapped_column(String(64), nullable=True)
    __table_args__ = (UniqueConstraint("creator_id", "idempotency_key", name="uq_run_creator_idempotency"),)

class Result(Base):
    __tablename__="results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    case_id: Mapped[str] = mapped_column(String(64))
    case_name: Mapped[str] = mapped_column(String(180))
    module: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(24))
    script_ref: Mapped[str|None] = mapped_column(String(100), nullable=True)
    assertion_revision: Mapped[str|None] = mapped_column(String(64), nullable=True)
    case_version: Mapped[int|None] = mapped_column(Integer, nullable=True)
    expected: Mapped[Any] = mapped_column(JSON)
    actual: Mapped[Any] = mapped_column(JSON)
    error_message: Mapped[str|None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float)
    started_at: Mapped[str] = mapped_column(String(40))
    finished_at: Mapped[str] = mapped_column(String(40))
    logs: Mapped[list] = mapped_column(JSON, default=list)

class RunLog(Base):
    __tablename__="run_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    case_id: Mapped[str|None] = mapped_column(String(64), nullable=True)
    timestamp: Mapped[str] = mapped_column(String(40), index=True)
    level: Mapped[str] = mapped_column(String(12))
    message: Mapped[str] = mapped_column(Text)

class Defect(Base):
    __tablename__="defects"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(180))
    severity: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    assignee: Mapped[str] = mapped_column(String(120), default="")
    run_id: Mapped[str|None] = mapped_column(ForeignKey("runs.id"), nullable=True)
    case_id: Mapped[str|None] = mapped_column(String(64), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    retest_run_ids: Mapped[list] = mapped_column(JSON, default=list)
    resolution_method: Mapped[str|None] = mapped_column(String(24), nullable=True)
    resolution_reason: Mapped[str|None] = mapped_column(Text, nullable=True)
    resolved_by: Mapped[str|None] = mapped_column(String(64), nullable=True)
    resolved_at: Mapped[str|None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[str] = mapped_column(String(40))
    updated_at: Mapped[str] = mapped_column(String(40))

class TelemetrySample(Base):
    __tablename__="telemetry"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), index=True)
    timestamp: Mapped[str] = mapped_column(String(40), index=True)
    payload: Mapped[dict] = mapped_column(JSON)

class Audit(Base):
    __tablename__="audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str] = mapped_column(String(100))
    timestamp: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
