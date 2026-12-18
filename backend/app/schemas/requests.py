from __future__ import annotations
from typing import Literal, Any
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, model_validator
from math import isfinite

Fault = Literal["bluetooth_timeout","hvac_feedback","battery_overheat","can_drop","sensor_anomaly","device_offline","signal_delay"]

def check_finite(value):
    if isinstance(value,float) and not isfinite(value):
        raise ValueError("JSON 数值必须为有限数字")
    if isinstance(value,dict):
        for key,item in value.items():
            check_finite(key);check_finite(item)
    elif isinstance(value,(list,tuple)):
        for item in value: check_finite(item)

class RequestBody(BaseModel):
    model_config=ConfigDict(extra="forbid", str_strip_whitespace=True,allow_inf_nan=False)
    @model_validator(mode="before")
    @classmethod
    def reject_nonfinite(cls,value):
        check_finite(value)
        return value

class Login(RequestBody):
    username: str=Field(min_length=1,max_length=64)
    password: str=Field(min_length=1,max_length=200)

class ProjectCreate(RequestBody):
    name: str=Field(min_length=1,max_length=120)
    description: str=""
    versions: list[str]=Field(default_factory=list,max_length=100)
    modules: list[str]=Field(default_factory=list,max_length=100)
    member_ids: list[str]=Field(default_factory=list,max_length=100)

class CaseCreate(RequestBody):
    project_id: str="demo-project"
    name: str=Field(min_length=1,max_length=180)
    module: str=Field(min_length=1,max_length=80)
    priority: str=Field(default="medium",max_length=20)
    preconditions: str=""
    steps: list[str]=Field(default_factory=list,max_length=100)
    expected: Any=""
    script_ref: str=Field(min_length=1,max_length=100)
    description: str=""

class CaseUpdate(RequestBody):
    name: str|None=Field(default=None,min_length=1,max_length=180)
    module: str|None=Field(default=None,min_length=1,max_length=80)
    priority: str|None=Field(default=None,max_length=20)
    preconditions: str|None=None
    steps: list[str]|None=Field(default=None,max_length=100)
    expected: Any=None
    script_ref: str|None=Field(default=None,min_length=1,max_length=100)
    description: str|None=None

class RunCreate(RequestBody):
    name: str=Field(min_length=1,max_length=180)
    device_id: str
    case_ids: list[str]=Field(min_length=1,max_length=100)
    faults: list[Fault]|None=None
    scheduled_at: datetime|None=None
    timeout_s: int=Field(default=120,ge=1,le=3600)

class FaultUpdate(RequestBody):
    faults: list[Fault]=Field(max_length=7)
    device_id: str="virtual-01"

class DeviceCreate(RequestBody):
    name: str=Field(min_length=1,max_length=120)
    project_id: str="demo-project"

class ReservationCreate(RequestBody):
    starts_at: datetime
    ends_at: datetime

class DefectCreate(RequestBody):
    title: str=Field(min_length=1,max_length=180)
    severity: Literal["critical","high","medium","low"]="medium"
    status: Literal["open","in_progress","resolved","closed"]="open"
    assignee: str=Field(default="",max_length=120)
    run_id: str|None=None
    case_id: str|None=None
    project_id: str="demo-project"
    description: str=""

class DefectUpdate(RequestBody):
    title: str|None=Field(default=None,min_length=1,max_length=180)
    severity: Literal["critical","high","medium","low"]|None=None
    status: Literal["open","in_progress","resolved","closed"]|None=None
    assignee: str|None=Field(default=None,max_length=120)
    description: str|None=None
    retest_run_ids: list[str]|None=Field(default=None,max_length=100)
    resolution_method: Literal["manual","retest"]|None=None
    resolution_reason: str|None=Field(default=None,max_length=2000)

class UserCreate(RequestBody):
    username: str=Field(min_length=3,max_length=64,pattern=r"^[a-zA-Z0-9_.-]+$")
    display_name: str=Field(min_length=1,max_length=120)
    role: Literal["admin","tester","developer"]
    password: str=Field(min_length=12,max_length=200)
    project_ids: list[str]=Field(default_factory=list,max_length=100)

class ProjectUpdate(RequestBody):
    name: str|None=Field(default=None,min_length=1,max_length=120)
    description: str|None=None
    versions: list[str]|None=Field(default=None,max_length=100)
    modules: list[str]|None=Field(default=None,max_length=100)
    member_ids: list[str]|None=Field(default=None,max_length=100)
