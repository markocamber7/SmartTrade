"""Rate limit: each signed-in person has their own budget; anonymous visitors are counted by real IP."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.ratelimit import SIGNED_IN_MIN, RateLimitMiddleware


def _app(per_minute: int) -> TestClient:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, per_minute=per_minute)

    @app.get("/api/x")
    def x() -> dict:
        return {"ok": True}

    return TestClient(app)


def test_signed_in_users_do_not_share_a_budget_behind_a_proxy():
    c = _app(5)
    a = {"Authorization": "Bearer token-of-ana-123", "X-Forwarded-For": "1.1.1.1"}
    b = {"Authorization": "Bearer token-of-bob-456", "X-Forwarded-For": "1.1.1.1"}
    assert all(c.get("/api/x", headers=a).status_code == 200 for _ in range(SIGNED_IN_MIN))
    assert c.get("/api/x", headers=a).status_code == 429
    assert c.get("/api/x", headers=b).status_code == 200  # same proxy IP, own budget


def test_anonymous_visitors_are_counted_by_their_real_ip():
    c = _app(3)  # TestClient connects from "testclient" (not a private address): the header is then ignored
    for _ in range(3):
        assert c.get("/api/x").status_code == 200
    assert c.get("/api/x").status_code == 429
