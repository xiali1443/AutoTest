"""FastAPI lifespan + REST + authorized WebSocket stream."""
from __future__ import annotations
import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, func
from app.api.routes import router
from app.api.dependencies import project_ids
from app.core.config import Settings
from app.core.security import decode_token
from app.repositories.database import Database, serialize, now
from app.models.entities import User, Run, RunLog, Device, TelemetrySample
from app.integrations.engine_adapter import EngineAdapter
from app.services.events import EventBus
from app.services.scheduler import Scheduler, run_view, TERMINAL
from app.services.seed import seed_demo

logger=logging.getLogger(__name__)

def create_app(settings:Settings|None=None):
    @asynccontextmanager
    async def lifespan(app):
        cfg=settings or Settings.from_env()
        db=Database(cfg.database_url); db.initialize()
        adapter=EngineAdapter(cfg.engine_mode); bus=EventBus()
        if cfg.demo: seed_demo(db,adapter)
        scheduler=Scheduler(db,adapter,bus,cfg.case_delay_s,max_workers=cfg.local_workers)
        app.state.settings=cfg;app.state.db=db;app.state.adapter=adapter;app.state.bus=bus;app.state.scheduler=scheduler
        scheduler.start(local=cfg.queue_mode=="local")
        try: yield
        finally:
            scheduler.stop();db.engine.dispose()

    app=FastAPI(title="AutoTest 智能汽车软件自动化测试平台",version="1.0.0",description="所有车辆、ECU、报文及故障均在本地虚拟环境内模拟。",lifespan=lifespan)
    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request,exc:RequestValidationError):
        # Pydantic may echo NaN/Infinity or non-serializable exception context in error input.
        # Return standard location/message/type only; never serialize the rejected raw body.
        return JSONResponse(status_code=422,content={"detail":[{"loc":list(e["loc"]),"msg":str(e["msg"]),"type":str(e["type"])} for e in exc.errors()]})
    cfg=settings or Settings.from_env()
    app.add_middleware(CORSMiddleware,allow_origins=list(cfg.cors_origins),allow_credentials=False,allow_methods=["GET","POST","PATCH","DELETE","OPTIONS"],allow_headers=["Authorization","Content-Type","Idempotency-Key"])
    app.include_router(router,prefix="/api/v1")
    @app.get("/health",include_in_schema=False)
    def health():
        return {"status":"ok","simulated":True}

    @app.websocket("/api/v1/ws")
    async def websocket(ws:WebSocket):
        # Browsers send the token via query; never log it in application diagnostics.
        state=app.state
        token=ws.query_params.get("token","")
        target=ws.query_params.get("run_id")
        origin=ws.headers.get("origin")
        if origin and origin not in state.settings.cors_origins:
            # Same-origin deployments/proxies are allowed.
            if origin.split("://",1)[-1] != ws.headers.get("host"):
                await ws.close(code=1008);return
        def auth():
            uid=decode_token(token,state.settings.jwt_secret)
            with state.db.session() as s:
                user=s.get(User,uid)
                if not user: raise ValueError("user not found")
                ids=project_ids(s,user)
                if target:
                    r=s.get(Run,target)
                    if not r or (ids is not None and r.project_id not in ids): raise ValueError("run not accessible")
                return ids
        try: projects=await asyncio.to_thread(auth)
        except Exception:
            await ws.close(code=1008);return
        await ws.accept()
        sent_runs={}
        def initial():
            with state.db.session() as s:
                return s.scalar(select(func.max(RunLog.id))) or 0,s.scalar(select(func.max(TelemetrySample.id))) or 0
        cursor_log,cursor_telemetry=await asyncio.to_thread(initial)
        def collect(last_log,last_telemetry):
            # DB polling works whether tests run in the API or a separate Celery worker.
            with state.db.session() as s:
                stmt=select(Run)
                if projects is not None: stmt=stmt.where(Run.project_id.in_(projects))
                if target: stmt=stmt.where(Run.id==target)
                runs=s.scalars(stmt.order_by(Run.created_at.desc()).limit(100)).all()
                allowed={r.id for r in runs};events=[]
                for r in runs:
                    marker=(r.status,r.progress,r.passed,r.failed,r.finished_at)
                    if sent_runs.get(r.id)!=marker:
                        sent_runs[r.id]=marker
                        events.append({"type":"run.progress","timestamp":now(),"run_id":r.id,"data":run_view(r)})
                log_rows=s.scalars(select(RunLog).where(RunLog.id>last_log).order_by(RunLog.id).limit(250)).all()
                for row in log_rows:
                    last_log=row.id
                    if row.run_id in allowed:
                        events.append({"type":"run.log","timestamp":row.timestamp,"run_id":row.run_id,"data":serialize(row)})
                devices=select(Device)
                if projects is not None: devices=devices.where(Device.project_id.in_(projects))
                dids={d.id for d in s.scalars(devices)}
                samples=s.scalars(select(TelemetrySample).where(TelemetrySample.id>last_telemetry).order_by(TelemetrySample.id).limit(250)).all()
                for row in samples:
                    last_telemetry=row.id
                    if row.device_id in dids:
                        events.append({"type":"telemetry","timestamp":row.timestamp,"data":row.payload})
                        if row.payload.get("alerts"):
                            events.append({"type":"alert","timestamp":row.timestamp,"data":{"device_id":row.device_id,"alerts":row.payload["alerts"]}})
                return last_log,last_telemetry,events
        iterations=0
        try:
            while True:
                if iterations%40==0:
                    projects=await asyncio.to_thread(auth)
                cursor_log,cursor_telemetry,events=await asyncio.to_thread(collect,cursor_log,cursor_telemetry)
                for event in events: await ws.send_json(event)
                iterations+=1
                try:
                    # Detect disconnect quickly; incoming text is never executed.
                    await asyncio.wait_for(ws.receive_text(),timeout=.3)
                except asyncio.TimeoutError: pass
        except (WebSocketDisconnect,RuntimeError): pass
        except Exception:
            logger.exception("websocket closed")
            try: await ws.close(code=1008)
            except Exception: pass
    return app

app=create_app()
