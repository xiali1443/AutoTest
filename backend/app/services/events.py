"""Bounded in-process notification journal; REST remains authoritative."""
from __future__ import annotations
from collections import deque
from threading import Lock
from app.repositories.database import now

class EventBus:
    def __init__(self):
        self.lock=Lock()
        self.events=deque(maxlen=2048)
        self.seq=0
    def publish(self,type,data,project_id,run_id=None):
        msg={"type":type,"timestamp":now(),"data":data}
        if run_id is not None: msg["run_id"]=run_id
        with self.lock:
            self.seq+=1
            self.events.append((self.seq,project_id,msg))
    def cursor(self):
        with self.lock: return self.seq
    def since(self,seq):
        with self.lock: return self.seq,[(project,ev) for n,project,ev in self.events if n>seq]
