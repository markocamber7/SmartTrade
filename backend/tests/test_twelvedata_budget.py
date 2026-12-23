"""Twelve Data free tier (800 calls a day): the app counts its calls, keeps part of the day for signals and open charts,
stops before the provider refuses, and never retries a failing series every few minutes."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core import state
from app.core.config import get_settings
from app.services.providers import twelvedata as TD
from app.services.providers.base import BULK, ProviderUnavailable


def _ok_client(calls: list[str]) -> httpx.Client:
    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.params["symbol"])
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "values": [
                    {"datetime": "2026-12-16", "open": "1", "high": "2", "low": "0.5", "close": "1.5", "volume": "10"}
                ],
            },
        )

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture()
def fresh_day(monkeypatch):
    monkeypatch.setattr(get_settings(), "twelvedata_daily_limit", 100)
    state.put(f"td_used:{TD._day()}", 0)
    state.put("td_status", {})
    monkeypatch.setattr(TD.TwelveDataProvider, "throttle", type("T", (), {"wait": lambda self: None})())
    yield


def test_calls_are_counted_and_stop_before_the_daily_limit(fresh_day):
    calls: list[str] = []
    p = TD.TwelveDataProvider("k", client=_ok_client(calls))
    for _ in range(80):
        p.get_candles("AAPL", "1d", 5)
    assert TD.usage()["used"] == 80 and len(calls) == 80
    with pytest.raises(ProviderUnavailable, match="dnevni limit"):
        p.get_candles("AAPL", "1d", 5)  # 100 - reserve 20
    assert len(calls) == 80 and TD.usage()["exhausted"]


def test_bulk_refresh_leaves_part_of_the_day_for_signals_and_charts(fresh_day):
    calls: list[str] = []
    p = TD.TwelveDataProvider("k", client=_ok_client(calls))
    token = BULK.set(True)
    try:
        for _ in range(60):
            p.get_candles("AAPL", "1d", 5)
        with pytest.raises(ProviderUnavailable, match="čuva"):
            p.get_candles("MSFT", "1d", 5)
    finally:
        BULK.reset(token)
    p.get_candles("EUR/USD", "15m", 5)  # a signal or an open chart still gets it
    assert calls[-1] == "EUR/USD"


def test_provider_saying_credits_are_gone_blocks_until_midnight(fresh_day):
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"status": "error", "code": 429, "message": "You have run out of API credits for the current day."},
        )

    p = TD.TwelveDataProvider("k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ProviderUnavailable, match="dnevni limit"):
        p.get_candles("AAPL", "1d", 5)
    assert TD.usage()["exhausted"] and "ponoć UTC" in TD.usage()["last_error"]


def test_failing_series_is_not_retried_by_every_refresh(db, monkeypatch):
    """Earlier the 5-minute refresh cleared the failure cooldown: one unsupported symbol cost ~288 calls a day."""
    from app.models import Instrument
    from app.services import market

    calls: list[str] = []

    class Throttle:
        min_interval_s = 7.5

    class Failing:
        name, is_demo, throttle = "twelvedata", False, Throttle()

        def supports(self, symbol, asset_class):
            return True

        def get_candles(self, symbol, tf, limit, provider_symbol=None):
            calls.append(symbol)
            raise ProviderUnavailable("Twelve Data: symbol not available on your plan")

    monkeypatch.setattr(get_settings(), "data_mode", "live")
    monkeypatch.setattr("app.services.providers.registry.live_providers", lambda _s: [Failing()])
    db.add(Instrument(symbol="ZZZ", name="Z", asset_class="etf", currency="USD"))
    db.commit()
    monkeypatch.setattr(market, "DEFER_SLOW_FETCH", False)  # as in the worker
    market._last_attempt.clear()
    market._last_error.clear()
    market.refresh_watchlist_candles(db)
    market.refresh_watchlist_candles(db)  # 5 minutes later
    state.put(market.WARM_KEY, [["ZZZ", "1d"]])  # a page view queued it again
    market.process_warm_queue(db)
    assert calls == ["ZZZ"]
    market._last_attempt[("ZZZ", "1d")] = datetime.now(UTC) - timedelta(hours=2)  # after the 1 h cooldown
    market.refresh_watchlist_candles(db)
    assert calls == ["ZZZ", "ZZZ"]
