"""Durable DB queue, one virtual task at a time per device, cooperative cancellation."""
from __future__ import annotations
import logging
import time
from threading import Event, Thread, Lock
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, or_, exists
from app.models.entities import Device, Run, Reservation, Result, RunLog, TelemetrySample
from app.repositories.database import now,serialize
from app.services.evidence import identity, validate_snapshot

log=logging.getLogger(__name__)
TERMINAL={"passed","failed","cancelled","error"}
def run_view(r):
    return dict(serialize(r,("snapshots","idempotency_key","request_fingerprint","cancel_requested")),execution_snapshots=r.snapshots)

class Scheduler:
    def __init__(self,db,adapter,bus,case_delay_s=.2,max_workers=4):
        self.db=db; self.adapter=adapter; self.bus=bus
        self.case_delay_s=case_delay_s
        if not 1<=max_workers<=16: raise ValueError("max_workers must be 1..16")
        self.max_workers=max_workers
        self.local_mode=False
        self.stop_event=Event(); self.wakeup=Event()
        self.lock=Lock(); self.active={}
        self.thread=None; self.telemetry_thread=None
        self.monitors={}
        self.monitor_faults={}
    def start(self,local=True):
        self.local_mode=local
        if local:
            self.recover()
            self.thread=Thread(target=self.loop,name="autotest-queue",daemon=True); self.thread.start()
        self.telemetry_thread=Thread(target=self.telemetry_loop,name="autotest-telemetry",daemon=True); self.telemetry_thread.start()
    def stop(self):
        self.stop_event.set(); self.wakeup.set()
        with self.lock:
            for engine in self.active.values(): engine.cancel()
        # Dispatcher waits for every trusted, cooperatively cancelled execution before DB disposal.
        for thread in (self.thread,self.telemetry_thread):
            if thread: thread.join()
        for monitor in self.monitors.values():
            if hasattr(monitor,"close"): monitor.close()
    def wake(self): self.wakeup.set()
    def recover(self):
        with self.db.session() as s:
            for r in s.scalars(select(Run).where(Run.status=="running")):
                r.status="error"; r.finished_at=now()
                s.add(RunLog(run_id=r.id,timestamp=now(),level="error",message="进程中断，已释放设备；可重试。"))
            for d in s.scalars(select(Device).where(Device.active_run_id.is_not(None))):
                d.active_run_id=None
                d.status="offline" if "device_offline" in d.faults else "online"
    def recover_expired(self):
        # Celery worker can die after claiming a run. Release its durable lock after deadline + grace.
        with self.db.session() as s:
            for r in s.scalars(select(Run).where(Run.status=="running")):
                if not r.started_at: continue
                started=datetime.fromisoformat(r.started_at.replace("Z","+00:00"))
                if datetime.now(timezone.utc) <= started+timedelta(seconds=r.timeout_s+30): continue
                result=s.execute(update(Run).where(Run.id==r.id,Run.status=="running").values(status="error",finished_at=now()))
                if result.rowcount:
                    d=s.get(Device,r.device_id)
                    if d and d.active_run_id==r.id:
                        d.active_run_id=None; d.status="offline" if "device_offline" in d.faults else "online"
                    s.add(RunLog(run_id=r.id,timestamp=now(),level="error",message="执行器失联，超时回收设备；可重试。"))
    def loop(self):
        # The dispatcher is the sole owner of future bookkeeping; execute() owns
        # independent engines and uses the durable per-device DB lock.
        futures={}
        with ThreadPoolExecutor(max_workers=self.max_workers,thread_name_prefix="autotest-run") as pool:
            while not self.stop_event.is_set():
                for rid,future in list(futures.items()):
                    if future.done():
                        del futures[rid]
                        try: future.result()
                        except Exception: log.exception("execution worker terminated: %s",rid)
                try:
                    while not self.stop_event.is_set() and len(futures)<self.max_workers:
                        rid=self.claim()
                        if not rid: break
                        future=pool.submit(self.execute,rid)
                        futures[rid]=future
                        future.add_done_callback(lambda _f: self.wakeup.set())
                except Exception:
                    log.exception("scheduler polling failed")
                self.wakeup.wait(.15); self.wakeup.clear()
            # Pool context waits for all submitted jobs. Even a stop racing the
            # claim/submit boundary executes cancellation and releases its lock.
    def claim(self):
        if not self.local_mode: self.recover_expired()
        with self.db.session() as s:
            ts=now()
            blocked=exists(select(Reservation.id).where(Reservation.device_id==Run.device_id,Reservation.starts_at<=ts,Reservation.ends_at>ts,Reservation.user_id!=Run.creator_id))
            rows=s.scalars(select(Run).join(Device,Device.id==Run.device_id).where(Run.status=="queued",or_(Run.scheduled_at.is_(None),Run.scheduled_at<=ts),Device.active_run_id.is_(None),Device.status=="online",~blocked).order_by(Run.created_at,Run.id).limit(100)).all()
            for r in rows:
                lock=s.execute(update(Device).where(Device.id==r.device_id,Device.active_run_id.is_(None),Device.status=="online").values(active_run_id=r.id,status="busy"))
                if lock.rowcount!=1: continue
                claim=s.execute(update(Run).where(Run.id==r.id,Run.status=="queued").values(status="running",started_at=now()))
                if claim.rowcount!=1:
                    s.rollback(); return None
                return r.id
        return None
    def append_log(self,rid,project,level,message,case_id=None):
        event={"timestamp":now(),"level":level.lower(),"message":str(message),"run_id":rid,"case_id":case_id}
        with self.db.session() as s:
            s.add(RunLog(**event))
        self.bus.publish("run.log",event,project,rid)
    def publish_run(self,rid):
        with self.db.session() as s:
            r=s.get(Run,rid)
            if r: self.bus.publish("run.progress",run_view(r),r.project_id,rid)
    def cancel_local(self,rid):
        with self.lock:
            engine=self.active.get(rid)
            if engine: engine.cancel()
    def persist_telemetry(self,snapshot,project,device,rid=None):
        snapshot=dict(snapshot,device_id=device,simulated=True,adapter=self.adapter.mode)
        snapshot["timestamp"]=now()
        with self.db.session() as s:
            s.add(TelemetrySample(device_id=device,timestamp=snapshot["timestamp"],payload=snapshot))
        self.bus.publish("telemetry",snapshot,project,rid)
        if snapshot.get("alerts"):
            self.bus.publish("alert",{"device_id":device,"alerts":snapshot["alerts"]},project,rid)
    def telemetry_loop(self):
        counter=0
        while not self.stop_event.is_set():
            try:
                with self.db.session() as s:
                    devices=[serialize(d) for d in s.scalars(select(Device))]
                for d in devices:
                    # Active runs publish their own samples; the free-running monitor cannot perturb assertions.
                    if d["active_run_id"]: continue
                    did=d["id"]
                    if did not in self.monitors: self.monitors[did]=self.adapter.create(did)
                    e=self.monitors[did]
                    faults=tuple(sorted(d["faults"]))
                    if self.monitor_faults.get(did)!=faults:
                        e.clear_faults()
                        for f in faults: e.inject_fault(f)
                        self.monitor_faults[did]=faults
                    snap=e.get_vehicle_state()
                    self.persist_telemetry(snap,d["project_id"],did)
                    with self.db.session() as s:
                        # Never overwrite a status/lock changed by a concurrent claim.
                        s.execute(update(Device).where(Device.id==did,Device.active_run_id.is_(None)).values(heartbeat_at=now()))
                counter+=1
                if counter%60==0:
                    with self.db.session() as s:
                        for d in devices:
                            keep=s.scalars(select(TelemetrySample.id).where(TelemetrySample.device_id==d["id"]).order_by(TelemetrySample.id.desc()).limit(600)).all()
                            if keep:
                                s.execute(delete(TelemetrySample).where(TelemetrySample.device_id==d["id"],TelemetrySample.id<min(keep)))
            except Exception: log.exception("telemetry update failed")
            self.stop_event.wait(1)
    def execute(self,rid):
        with self.db.session() as s:
            r=s.get(Run,rid)
            if not r or r.status!="running": return
            data=serialize(r)
        project=data["project_id"]; device=data["device_id"]
        engine=None; final="error"; deadline=time.monotonic()+data["timeout_s"]
        expired=Event(); watch_stop=Event()
        def watch():
            while not watch_stop.wait(.1):
                try:
                    with self.db.session() as s: requested=s.get(Run,rid).cancel_requested
                    if time.monotonic()>=deadline: expired.set()
                    if requested or expired.is_set() or self.stop_event.is_set():
                        if engine: engine.cancel()
                except Exception: log.exception("cancel monitor failed")
        watcher=None
        try:
            catalogue={c["id"]:c for c in self.adapter.catalogue()}
            for snap in data["snapshots"]: validate_snapshot(snap,catalogue)
            engine=self.adapter.create(device)
            with self.lock: self.active[rid]=engine
            for fault in data["faults"]: engine.inject_fault(fault)
            watcher=Thread(target=watch,name="autotest-cancel-watch",daemon=True); watcher.start()
            self.publish_run(rid)
            self.append_log(rid,project,"info",f"启动虚拟测试（{self.adapter.mode}）: {data['name']}")
            for index,case in enumerate(data["snapshots"]):
                with self.db.session() as s:
                    cancelled=s.get(Run,rid).cancel_requested
                if cancelled or self.stop_event.is_set() or time.monotonic()>=deadline:
                    if time.monotonic()>=deadline: expired.set()
                    break
                cid=case["id"]
                def on_event(ev):
                    kind=ev.get("type"); payload=ev.get("data") or {}
                    if kind=="run.log":
                        self.append_log(rid,project,payload.get("level","info"),payload.get("message",str(payload)),cid)
                    elif kind=="telemetry":
                        self.persist_telemetry(payload,project,device,rid)
                summary=engine.run([case["script_ref"]],run_id=rid,on_event=on_event,case_delay_s=self.case_delay_s,expected_revisions={case["script_ref"]:case["assertion_revision"]})
                results=summary.get("results",[])
                if not results:
                    if summary.get("status")=="cancelled": break
                    raise RuntimeError("Engine returned no result")
                if len(results)!=1:
                    raise RuntimeError("Unexpected engine result count")
                rr=results[0]
                if identity(rr)!=identity(case): raise RuntimeError("Engine result assertion revision differs from pinned snapshot")
                status=rr["status"]
                if status not in {"passed","failed","cancelled","error"}:
                    raise RuntimeError(f"Unexpected result status: {status}")
                with self.db.session() as s:
                    r=s.get(Run,rid)
                    s.add(Result(run_id=rid,case_id=cid,case_name=case["name"],module=case["module"],status=status,script_ref=case["script_ref"],assertion_revision=case["assertion_revision"],case_version=case["version"],
                                 expected=rr.get("expected"),actual=rr.get("actual"),error_message=rr.get("error_message"),
                                 duration_ms=float(rr.get("duration_ms",0)),started_at=rr.get("started_at") or now(),finished_at=rr.get("finished_at") or now(),logs=rr.get("logs",[])))
                    if status=="passed": r.passed+=1
                    elif status=="failed": r.failed+=1
                    r.progress=round((index+1)/r.total*100)
                self.publish_run(rid)
                if status=="cancelled": break
            with self.db.session() as s:
                r=s.get(Run,rid)
                if expired.is_set() or time.monotonic()>=deadline: final="error"
                elif r.cancel_requested or self.stop_event.is_set(): final="cancelled"
                elif s.scalar(select(Result.id).where(Result.run_id==rid,Result.status=="error").limit(1)): final="error"
                elif r.progress!=100: final="cancelled"
                elif r.failed: final="failed"
                else: final="passed"
        except Exception as exc:
            log.exception("run %s failed",rid)
            self.append_log(rid,project,"error",f"执行异常: {type(exc).__name__}: {exc}")
            final="error"
        finally:
            watch_stop.set()
            if watcher: watcher.join(timeout=1)
            if engine and hasattr(engine,"close"): engine.close()
            with self.lock: self.active.pop(rid,None)
            with self.db.session() as s:
                r=s.get(Run,rid); d=s.get(Device,device)
                if r.cancel_requested and not expired.is_set() and final!="error": final="cancelled"
                if r.status=="running": r.status=final; r.finished_at=now()
                else: final=r.status
                if d and d.active_run_id==rid:
                    d.active_run_id=None
                    d.status="offline" if "device_offline" in d.faults else "online"
            self.append_log(rid,project,"error" if final=="error" else "info",
                            "执行超时" if expired.is_set() else f"任务结束: {final}")
            self.publish_run(rid)
