"""Optional Redis/Celery worker. Database remains authoritative."""
import os
from celery import Celery
from app.core.config import Settings
from app.repositories.database import Database
from app.integrations.engine_adapter import EngineAdapter
from app.services.events import EventBus
from app.services.scheduler import Scheduler

celery=Celery("autotest",broker=os.getenv("CELERY_BROKER_URL","redis://127.0.0.1:6379/0"))
celery.conf.update(task_ignore_result=True,task_serializer="json",accept_content=["json"],
                   beat_schedule={"check-due-runs":{"task":"autotest.process_due","schedule":1.0}})
@celery.task(name="autotest.process_due")
def process_due():
    cfg=Settings.from_env(); db=Database(cfg.database_url)
    try:
        scheduler=Scheduler(db,EngineAdapter(cfg.engine_mode),EventBus(),cfg.case_delay_s)
        rid=scheduler.claim()
        if rid: scheduler.execute(rid)
    finally:
        db.engine.dispose()
