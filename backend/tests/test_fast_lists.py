"""Screens that assess many elements (Fundamentalna analiza, Tržišta) never wait on a rate-limited price source:
they read stored candles and queue stale series for the worker; the news-desk assessment is computed once."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.config import get_settings


def _slow_provider(monkeypatch, calls):
    from app.services.providers.base import CandleDTO

    class Throttle:
        min_interval_s = 7.5

    class Prov:
        name, is_demo, throttle = "slow", False, Throttle()

        def supports(self, symbol, asset_class):
            return True

        def get_candles(self, symbol, tf, limit, provider_symbol=None):
            calls.append(symbol)
            return [CandleDTO(datetime(2026, 12, 1, tzinfo=UTC), 1.0, 1.1, 0.9, 1.05, 0)]

    monkeypatch.setattr(get_settings(), "data_mode", "live")
    monkeypatch.setattr("app.services.providers.registry.live_providers", lambda _s: [Prov()])


def test_stale_series_is_queued_not_fetched_when_fetch_is_off(db, monkeypatch):
    from app.core import state
    from app.models import Instrument
    from app.services import market

    calls: list[str] = []
    _slow_provider(monkeypatch, calls)
    db.add(Instrument(symbol="NVDA", name="NVIDIA", asset_class="stock", currency="USD"))
    db.commit()
    monkeypatch.setattr(market, "DEFER_SLOW_FETCH", False)  # as in the worker (the API defers every slow source)
    market._last_attempt.clear()
    market._last_error.clear()
    state.put(market.WARM_KEY, [])
    view = market.instrument_view(db, db.get(Instrument, "NVDA"), set(), None, fetch=False)
    assert calls == [] and view["price"] is None
    assert ["NVDA", "1d"] in state.get(market.WARM_KEY)  # the worker fetches it
    market.instrument_view(db, db.get(Instrument, "NVDA"), set(), None)  # the worker fetches
    assert calls == ["NVDA"]


def test_news_desk_assessment_is_computed_once(client, monkeypatch):
    from app.services import news_desk as N

    n = {"assess": 0}
    real = N.assess

    def counted(*a, **kw):
        n["assess"] += 1
        return real(*a, **kw)

    monkeypatch.setattr(N, "assess", counted)
    assert client.get("/api/news-desk?symbol=EURUSD").status_code == 200
    first = n["assess"]
    assert first > 1
    assert client.get("/api/news-desk?symbol=XAUUSD").status_code == 200
    assert n["assess"] == first  # same cards from the cache (XAUUSD is on the watchlist)
    client.put("/api/news-desk/weights", json={"macro": 0.5, "micro": 0.2, "news": 0.2, "cot": 0.1})
    assert client.get("/api/news-desk?symbol=EURUSD").status_code == 200
    assert n["assess"] == 2 * first  # new weights: assessed again


def test_fred_never_blocks_list_pages(monkeypatch, tmp_path):
    """The slow FRED download (≈10 s) runs in the background for list pages; the result is shared through the cache
    volume, and a failed download does not make every request wait again."""
    import pandas as pd
    import pytest

    from app.services import quant as QS

    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(QS, "_cache", {})
    monkeypatch.setattr(QS, "_FRED_FAIL", {})
    calls: list[str] = []
    started: list[str] = []

    def fake_load(sid):
        calls.append(sid)
        s = pd.Series([5000.0, 5050.0], index=pd.to_datetime(["2026-12-14", "2026-12-15"]))
        QS._cache[f"fred:{sid}"] = (QS.time.time(), s)
        (tmp_path / "fred").mkdir(exist_ok=True)
        (tmp_path / "fred" / f"{sid}.json").write_text(
            QS.json.dumps({"at": QS.time.time(), "d": ["2026-12-14", "2026-12-15"], "v": [5000.0, 5050.0]})
        )
        return s

    monkeypatch.setattr(QS, "_fred_load", fake_load)
    monkeypatch.setattr(QS, "_fred_background", lambda sid: started.append(sid))
    assert QS.index_close("US500", wait=False) is None  # nothing cached: no waiting, download started
    assert started == ["SP500"] and calls == []
    assert QS.index_close("US500")["price"] == 5050.0  # single element: downloads
    QS._cache.clear()  # e.g. the API process after the worker filled the shared cache
    assert QS.index_close("US500", wait=False)["price"] == 5050.0 and calls == ["SP500"]

    def boom(sid):
        calls.append(sid)
        raise QS.httpx.ConnectError("timeout")

    monkeypatch.setattr(QS, "_fred_load", boom)
    with pytest.raises(QS.httpx.HTTPError):
        QS._fred("NASDAQ100")
    with pytest.raises(QS.NotReady):  # failed a moment ago: the next request does not wait again
        QS._fred("NASDAQ100")
    assert calls.count("NASDAQ100") == 1
