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
    s = get_settings()
    app = FastAPI(title="SmartTrade API", version="0.1.0", lifespan=lifespan)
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
