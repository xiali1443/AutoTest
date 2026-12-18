from __future__ import annotations
import os
from pathlib import Path
from dataclasses import dataclass

ROOT = Path(__file__).resolve().parents[2]

@dataclass(frozen=True)
class Settings:
    database_url: str
    jwt_secret: str
    demo: bool
    engine_mode: str
    cors_origins: tuple[str, ...]
    queue_mode: str
    case_delay_s: float
    local_workers: int = 4

    @classmethod
    def from_env(cls) -> "Settings":
        demo = os.getenv("AUTOTEST_DEMO", "1") == "1"
        secret = os.getenv("JWT_SECRET", "autotest-local-demo-only-2026-change-this")
        if not demo and (len(secret) < 32 or secret.startswith(("autotest-local", "change-me"))):
            raise RuntimeError("Set a strong JWT_SECRET (>=32 characters) outside demo mode")
        if os.getenv("DATABASE_URL"):
            url = os.environ["DATABASE_URL"]
        else:
            (ROOT / "data").mkdir(exist_ok=True)
            url = f"sqlite:///{ROOT / 'data/autotest.db'}"
        mode = os.getenv("ENGINE_MODE", "real")
        queue = os.getenv("QUEUE_MODE", "local")
        if mode not in {"real","mock"} or queue not in {"local","celery"}:
            raise RuntimeError("Invalid ENGINE_MODE or QUEUE_MODE")
        if not demo and mode == "mock":
            raise RuntimeError("Mock is demo-only")
        workers=int(os.getenv("AUTOTEST_LOCAL_WORKERS","4"))
        if not 1<=workers<=16: raise RuntimeError("AUTOTEST_LOCAL_WORKERS must be 1..16")
        return cls(url, secret, demo, mode,
                   tuple(x.strip() for x in os.getenv("CORS_ORIGINS","http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080,http://127.0.0.1:8080,http://localhost:3000,http://127.0.0.1:3000").split(",") if x.strip()),
                   queue, float(os.getenv("CASE_DELAY_S", "0.2")),workers)
