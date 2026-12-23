"""Signali feed: long periods, one strategy's whole history, and when live recording started."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models import TradeSignal


def _sig(db, key: str, strategy: str, days_ago: int, result: float | None = 1.0) -> None:
    db.add(
        TradeSignal(
            key=key,
            strategy=strategy,
            symbol="EURUSD",
            direction="long",
            phase="tp" if result is not None else "order_ready",
            entry=1.1,
            stop=1.09,
            target=1.12,
            rr=2.0,
            result_r=result,
            meta={},
            created_at=datetime.now(UTC) - timedelta(days=days_ago),
        )
    )


def test_feed_goes_back_months_and_filters_one_strategy(client, db):
    for i, d in enumerate([2, 20, 45, 100, 200]):
        _sig(db, f"s{i}", "ict_marko_v31", d)  # SimpleICT ("TRADING")
    _sig(db, "ict1", "ICT_FVG", 50)
    db.commit()

    week = client.get("/api/signals/feed?days=7").json()
    assert sum(x["strategy"] == "TRADING" for x in week["items"]) == 1

    year = client.get("/api/signals/feed?days=365&strategy=TRADING").json()
    trading = [x for x in year["items"] if x["strategy"] == "TRADING"]
    assert len(trading) == 5 and year["total"] == len(year["items"]) == 5  # only that strategy
    assert year["strategy"] == "TRADING" and year["days"] == 365
    assert (
        year["first_signal"]
        and year["first_signal"][:10] == (datetime.now(UTC) - timedelta(days=200)).date().isoformat()
    )
    keys = {x["key"] for x in year["strategies"]}
    assert {"TRADING", "ICT_FVG"} <= keys  # every catalogue strategy, even without signals in the period

    ict = client.get("/api/signals/feed?days=0&strategy=ICT_FVG").json()
    assert [x["strategy"] for x in ict["items"]] == ["ICT_FVG"] and ict["days"] == 3650

    unknown = client.get("/api/signals/feed?days=90&strategy=NEMA").json()
    assert unknown["strategy"] is None  # unknown key = all strategies
    assert sum(x["strategy"] == "TRADING" for x in unknown["items"]) == 3


def test_feed_without_signals_says_so(client):
    d = client.get("/api/signals/feed?days=30&strategy=TRADING").json()
    assert d["items"] == [] and d["first_signal"] is None


def test_sent_history_only_enabled_or_bot_and_current_choice(client):
    """Pregled: history lists only strategies whose signals you receive or that run in your Trading Bot."""
    hub = client.get("/api/strategy-hub").json()
    keys = {x["key"] for x in hub["items"] if x["push"] or x["in_bot"]}
    d = client.get("/api/signals/sent").json()
    assert all(x["strategy"] in keys for x in d["items"])
    assert hub["current"] is None
    key = hub["items"][0]["key"]
    assert client.put(f"/api/strategy-hub/{key}", json={"current": True}).status_code == 200
    assert client.get("/api/strategy-hub").json()["current"] == key
    client.put(f"/api/strategy-hub/{key}", json={"current": False})
    assert client.get("/api/strategy-hub").json()["current"] is None
