from app.core.db import session_factory
from app.services.trading import run_live_engine


def test_overview_unverified_by_default_or_from_lab(client):
    d = client.get("/api/trading/overview").json()
    s = d["strategy"]
    assert s["family"] and "validated" in s
    assert "nije financijski savjet" in d["disclaimer"]


def test_live_view_demo_is_labelled(client):
    d = client.get("/api/trading/live/EURUSD").json()
    assert d["status"] == "ok" and d["is_demo"] is True
    assert len(d["candles"]) == 288
    assert d["phase"] in {"čeka", "zone_touched", "trigger", "order_ready", "filled"}


def test_live_engine_job_runs_and_stores_signals(client):
    with session_factory()() as db:
        rep = run_live_engine(db)
    assert set(rep) == {"EURUSD", "GBPUSD"}
    items = client.get("/api/trading/signals").json()["items"]
    assert all(i["is_demo"] for i in items)


def test_history_endpoint(client):
    d = client.get("/api/trading/history?limit=5").json()
    assert "total" in d and len(d["items"]) <= 5


def test_trend_endpoint(client):
    d = client.get("/api/trading/trend").json()
    assert d["validated"] is False and "nije financijski savjet" in d["disclaimer"]
    assert d["status"] in ("ok", "no_data")


def test_crypto_trend_endpoint(client):
    d = client.get("/api/trading/crypto-trend").json()
    assert d["validated"] is False and len(d["coins"]) == 22
    assert all(c["status"] in ("ok", "no_data") for c in d["coins"])


def test_forward_endpoint(client):
    d = client.get("/api/trading/forward").json()
    assert "summary" in d and "trades" in d
