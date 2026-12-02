"""Small shared state between the worker and the API (last source status, job runs). Redis when available,
process memory otherwise. Only non-secret status text is stored."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import get_settings

_MEM: dict[str, str] = {}


def _client():
    try:
        import redis

        r = redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.3)
        r.ping()
        return r
    except Exception:
        return None


def put(key: str, value: Any) -> None:
    raw = json.dumps(value, default=str)
    r = _client()
    if r is not None:
        try:
            r.set(f"smarttrade:{key}", raw)
            return
        except Exception:
            pass
    _MEM[key] = raw


def get(key: str, default: Any = None) -> Any:
    r = _client()
    raw = None
    if r is not None:
        try:
            v = r.get(f"smarttrade:{key}")
            raw = v.decode() if v else None
        except Exception:
            raw = None
    raw = raw or _MEM.get(key)
    return json.loads(raw) if raw else default
