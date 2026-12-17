from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ["API_TOKEN"] = "test-token"
os.environ["DATA_MODE"] = "demo"
os.environ["REDIS_URL"] = "redis://localhost:1/0"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["VAPID_PUBLIC_KEY"] = ""
os.environ["VAPID_PRIVATE_KEY"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.core.db import Base, get_engine  # noqa: E402


@pytest.fixture(autouse=True)
def _inline_refresh(monkeypatch):
    """Tests check what a fetch stores, so a stale series is refreshed inside the call (as in the worker), not on a
    background thread as in the API process."""
    from app.services import market

    monkeypatch.setattr(market, "BACKGROUND_REFRESH", False)


@pytest.fixture()
def db_engine():
    import app.models  # noqa: F401  (register every table before create_all, whatever the test imports)
    from app.api.news_desk import forget_cards

    forget_cards()  # per-process cache of the news desk assessment must not leak between tests
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine


@pytest.fixture()
def db(db_engine):
    from app.core.db import session_factory

    s = session_factory()()
    yield s
    s.close()


@pytest.fixture()
def client(db_engine):
    from app.main import create_app

    with TestClient(create_app()) as c:
        c.headers.update({"Authorization": "Bearer test-token"})
        yield c
