"""Trusted static engine catalogue. Never runs user-provided code."""
from __future__ import annotations
import time
from threading import Event
from app.repositories.database import now
from app.services.evidence import canonical_hash

FAULTS={"bluetooth_timeout","hvac_feedback","battery_overheat","can_drop","sensor_anomaly","device_offline","signal_delay"}
_MOCK_CASES = [
    {"id":"MOCK-BT","name":"[Mock] 蓝牙连接","module":"cockpit","priority":"high","preconditions":"虚拟车辆在线","steps":["连接","核对结果"],"expected":True,"script_ref":"MOCK-BT","description":"独立后端开发适配器，非真实引擎"},
    {"id":"MOCK-SOC","name":"[Mock] 电池电量范围","module":"battery","priority":"medium","preconditions":"","steps":["读取电量","检查范围"],"expected":"0..100","script_ref":"MOCK-SOC","description":"独立开发适配器"}
]

def mock_catalogue():
    return [dict(c,assertion_revision=canonical_hash({"adapter":"mock","semantics":"1","case":c}),assertion_version="1",engine_semantics_version="mock-1") for c in _MOCK_CASES]

class MockEngine:
    def __init__(self, seed=42, device_id="virtual-01"):
        self.device_id=device_id
        self.faults=[]
        self.tick=0
        self.stop=Event()
    def inject_fault(self,name,config=None):
        if name not in FAULTS: raise ValueError(name)
        if name not in self.faults: self.faults.append(name)
    def clear_faults(self): self.faults.clear()
    def cancel(self): self.stop.set()
    def get_vehicle_state(self,advance=True):
        if advance: self.tick+=1
        doors=dict.fromkeys(("front_left","front_right","rear_left","rear_right"),False)
        return dict(timestamp=now(),device_id=self.device_id,simulated=True,adapter="mock",speed_kph=20+self.tick%20,
                    rpm=800+self.tick%20*50,soc_pct=75.0,voltage_v=380,current_a=18,battery_temp_c=65 if "battery_overheat" in self.faults else 28,
                    doors=doors,windows=dict.fromkeys(doors,0),lights_on=False,locked=False,seatbelt_fastened=True,
                    bluetooth_connected="bluetooth_timeout" not in self.faults,volume=35,hvac_on=True,hvac_temp_c=22,
                    seat_heating=False,display_on=True,alerts=list(self.faults),can_frames=[])
    def run(self,case_ids,run_id=None,on_event=None,case_delay_s=.2,expected_revisions=None):
        catalogue={c["id"]:c for c in mock_catalogue()}
        if expected_revisions is not None and expected_revisions!={cid:catalogue[cid]["assertion_revision"] for cid in case_ids}:
            raise ValueError("Mock assertion revision mismatch")
        results=[]
        for cid in case_ids:
            started=now(); t=time.monotonic()
            if self.stop.wait(case_delay_s): break
            snap=self.get_vehicle_state()
            c=catalogue[cid]
            actual=snap["bluetooth_connected"] if cid=="MOCK-BT" else snap["soc_pct"]
            ok=actual is True if cid=="MOCK-BT" else 0<=actual<=100
            msg=f"mock assertion: {actual}"
            if on_event:
                on_event({"type":"run.log","data":{"level":"info","message":msg},"run_id":run_id})
                on_event({"type":"telemetry","data":snap,"run_id":run_id})
            results.append(dict(run_id=run_id,case_id=cid,script_ref=cid,assertion_revision=c["assertion_revision"],case_name=c["name"],module=c["module"],status="passed" if ok else "failed",expected=c["expected"],actual=actual,error_message=None if ok else "模拟断言失败",duration_ms=(time.monotonic()-t)*1000,started_at=started,finished_at=now(),logs=[msg]))
        return {"run_id":run_id,"status":"cancelled" if self.stop.is_set() else ("failed" if any(x["status"]=="failed" for x in results) else "passed"),"results":results}

class EngineAdapter:
    def __init__(self,mode):
        self.mode=mode
    def catalogue(self):
        if self.mode=="mock":
            return mock_catalogue()
        from engine import list_cases
        return list_cases()
    def create(self,device_id):
        if self.mode=="mock": return MockEngine(device_id=device_id)
        from engine import TestEngine
        return TestEngine(seed=42,device_id=device_id)
    def registered(self):
        return {c["id"] for c in self.catalogue()}
