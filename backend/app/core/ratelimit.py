"""Small in-process sliding-window rate limiter.

Signed-in requests are counted per token (each person has their own budget: every screen asks for 5-10 things and
some poll), anonymous ones per real client IP (behind nginx/Caddy every request would otherwise share the proxy's IP,
so one busy visitor would lock everybody out)."""

from __future__ import annotations

import hashlib
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

SIGNED_IN_MIN = 600  # a person clicking through the app quickly stays well under this
PER_IP_FACTOR = 10  # all tokens from one address together (a household or office shares one IP)


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, per_minute: int = 120) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.per_minute = per_minute
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def _keys(self, request: Request) -> list[tuple[str, int]]:
        from app.core.security import client_ip

        ip = client_ip(request)
        token = (request.headers.get("authorization") or "")[7:].strip()
        if (request.headers.get("authorization") or "").lower().startswith("bearer ") and token:
            digest = hashlib.sha256(token.encode()).hexdigest()[:24]
            per_user = max(self.per_minute, SIGNED_IN_MIN)
            # own budget per token; made-up tokens cannot buy unlimited requests: the address has a ceiling too
            return [(f"t:{digest}", per_user), (f"ipall:{ip}", per_user * PER_IP_FACTOR)]
        return [(f"ip:{ip}", self.per_minute)]

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.url.path.startswith("/api/health"):
            return await call_next(request)
        now = time.monotonic()
        queues = []
        for key, limit in self._keys(request):
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= limit:
                return JSONResponse({"detail": "Previše zahtjeva, pokušaj za minutu."}, status_code=429)
            queues.append(q)
        for q in queues:
            q.append(now)
        if len(self.hits) > 20000:  # forget idle clients so the table cannot grow without bound
            for k in [k for k, v in self.hits.items() if not v or now - v[-1] > 60]:
                del self.hits[k]
        return await call_next(request)
