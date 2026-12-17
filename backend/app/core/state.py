"""Small shared state between the worker and the API (last source status, job runs). Redis when available,
process memory otherwise. Only non-secret status text is stored."""

from __future__ import annotations

import json
import time
from typing import Any

from app.core.config import get_settings

_MEM: dict[str, str] = {}


_R: Any = None
_R_URL = ""
_R_DOWN_UNTIL = 0.0
RETRY_S = 30.0


def _client():
    """One shared Redis client (its own connection pool) per process. Earlier every get/put opened a new connection
    and pinged it, which cost a round trip per call (hundreds per page). When Redis is down, process memory is used
    and Redis is tried again after RETRY_S."""
    global _R, _R_URL, _R_DOWN_UNTIL
    url = get_settings().redis_url
    if _R is not None and url == _R_URL:
        return _R
    if time.monotonic() < _R_DOWN_UNTIL and url == _R_URL:
        return None
    try:
        import redis

        r = redis.Redis.from_url(url, socket_timeout=0.3, socket_connect_timeout=0.3)
        r.ping()
        _R, _R_URL = r, url
        return r
    except Exception:
        _R, _R_URL, _R_DOWN_UNTIL = None, url, time.monotonic() + RETRY_S
        return None


def _lost() -> None:
    """A command failed: drop the client so the next call reconnects (or falls back to memory)."""
    global _R, _R_DOWN_UNTIL
    _R, _R_DOWN_UNTIL = None, time.monotonic() + RETRY_S


def put(key: str, value: Any) -> None:
    raw = json.dumps(value, default=str)
    r = _client()
    if r is not None:
        try:
            r.set(f"smarttrade:{key}", raw)
            return
        except Exception:
            _lost()
    _MEM[key] = raw


def get(key: str, default: Any = None) -> Any:
    r = _client()
    raw = None
    if r is not None:
        try:
            v = r.get(f"smarttrade:{key}")
            raw = v.decode() if v else None
        except Exception:
            _lost()
            raw = None
    raw = raw or _MEM.get(key)
    return json.loads(raw) if raw else default


def incr(key: str, by: int = 1, ttl_s: int = 2 * 86400) -> int:
    """Counter shared by the API and the worker (Redis INCR; process memory without Redis)."""
    r = _client()
    if r is not None:
        try:
            n = int(r.incrby(f"smarttrade:{key}", by))
            if n == by:
                r.expire(f"smarttrade:{key}", ttl_s)
            return n
        except Exception:
            _lost()
    n = int(json.loads(_MEM.get(key, "0"))) + by
    _MEM[key] = json.dumps(n)
    return n
