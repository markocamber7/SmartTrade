"""FastAPI application entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router as api_router
from app.core.config import get_settings
from app.core.db import session_factory
from app.core.ratelimit import RateLimitMiddleware
from app.core.security import ensure_default_user


@asynccontextmanager
async def lifespan(_: FastAPI):  # type: ignore[no-untyped-def]
    try:
        with session_factory()() as db:
            ensure_default_user(db)
            from app.services.catalog import seed_instruments

            seed_instruments(db)
    except Exception as exc:  # DB may not be migrated yet; health endpoint reports it
        print(f"[startup] seeding skipped: {exc}")
    yield


def create_app() -> FastAPI:
    from app.services import market

    market.DEFER_SLOW_FETCH = True  # web requests never wait on rate-limited sources (see market.py)
    market.BACKGROUND_REFRESH = True  # stored candles are served at once and refreshed in the background
    s = get_settings()
    prod = s.app_env == "prod"
    app = FastAPI(
        title="SmartTrade API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if prod else "/api/docs",
        redoc_url=None,
        openapi_url=None if prod else "/api/openapi.json",
    )
    if prod and (s.api_token == "change-me-local-token" or len(s.api_token) < 16):
        raise RuntimeError("APP_ENV=prod zahtijeva jak API_TOKEN (min. 16 znakova, ne zadani).")

    @app.middleware("http")
    async def security_headers(request, call_next):  # type: ignore[no-untyped-def]
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    app.add_middleware(RateLimitMiddleware, per_minute=s.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(api_router)
    return app


app = create_app()
