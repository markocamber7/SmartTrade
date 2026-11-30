from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db

router = APIRouter()


@router.get("/api/health")
def health(db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # pragma: no cover - reported, not raised
        db_ok = False
    redis_ok: bool | None = None
    try:
        import redis

        redis_ok = bool(redis.Redis.from_url(s.redis_url, socket_timeout=0.5).ping())
    except Exception:
        redis_ok = False
    return {"status": "ok" if db_ok else "degraded", "db": db_ok, "redis": redis_ok, "env": s.app_env}
