from datetime import UTC, datetime

import httpx

from app.core.config import get_settings
from app.services.providers.binance import BinanceProvider
from app.services.providers.oanda import OandaProvider, parse_rfc3339
from app.services.providers.registry import choose_provider
from app.services.providers.twelvedata import TwelveDataProvider


def test_watchlist_demo_labelled(client):
    r = client.get("/api/watchlist")
    assert r.status_code == 200
    body = r.json()
    assert body["any_demo"] is True
    item = body["items"][0]
    assert item["is_demo"] is True and item["status"] == "ok"
    assert len(item["sparkline"]) == 30
    assert item["risk"]["level"] in {"Nizak", "Srednji", "Visok"}


def test_favorites_persist(client):
    assert client.post("/api/favorites/BTCUSDT").json()["is_favorite"] is True
    assert client.get("/api/favorites").json()["symbols"] == ["BTCUSDT"]
    items = client.get("/api/watchlist").json()["items"]
    assert items[0]["symbol"] == "BTCUSDT" and items[0]["is_favorite"]
    client.delete("/api/favorites/BTCUSDT")
    assert client.get("/api/favorites").json()["symbols"] == []
    assert client.post("/api/favorites/NOPE").status_code == 404


def test_instrument_detail_has_explanations(client):
    d = client.get("/api/instruments/AAPL").json()
    assert d["candles"] and d["risk"]["factors"]
    assert {f["key"] for f in d["risk"]["factors"]} == {"volatility", "drawdown", "correlation", "liquidity"}


def test_no_data_when_live_source_fails(client, monkeypatch):
    """In live mode a failing source must yield 'no_data' — never fake numbers."""
    s = get_settings()
    monkeypatch.setattr(s, "data_mode", "live")
    failing = BinanceProvider(httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(503))))
    monkeypatch.setattr("app.services.providers.registry.live_providers", lambda _s: [failing])
    from app.services import market

    market._last_attempt.clear()
    market._last_error.clear()
    d = client.get("/api/instruments/BTCUSDT").json()
    assert d["status"] == "no_data" and d["price"] is None and d["is_demo"] is False
    d2 = client.get("/api/instruments/AAPL").json()  # no live provider for stocks in live mode
    assert d2["status"] == "no_data"


def test_live_binance_candles_are_stored(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "data_mode", "live")
    t0 = int(datetime.now(UTC).timestamp() * 1000) - 86400_000 * 40

    def handler(req: httpx.Request) -> httpx.Response:
        rows = [
            [t0 + i * 86400_000, "1", "2", "0.5", str(1 + i / 100), "0", 0, "1000000", 0, 0, 0, 0]
            for i in range(40)
        ]
        return httpx.Response(200, json=rows)

    prov = BinanceProvider(httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr("app.services.providers.registry.live_providers", lambda _s: [prov])
    from app.services import market

    market._last_attempt.clear()
    market._last_error.clear()
    d = client.get("/api/instruments/ETHUSDT").json()
    assert d["status"] == "ok" and d["source"] == "binance" and not d["is_demo"]
    assert abs(d["price"] - 1.39) < 1e-9


def test_registry_auto_falls_back_to_demo(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "data_mode", "auto")
    c = choose_provider("AAPL", "stock", providers=[])
    assert c.provider is not None and c.provider.is_demo


def test_twelvedata_parsing_and_error():
    ok = {
        "status": "ok",
        "values": [
            {"datetime": "2024-01-03", "open": "2", "high": "3", "low": "1", "close": "2.5", "volume": "10"},
            {"datetime": "2024-01-02", "open": "1", "high": "2", "low": "0.5", "close": "1.5", "volume": "9"},
        ],
    }
    p = TwelveDataProvider(
        "k", httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=ok)))
    )
    p.throttle.min_interval_s = 0
    c = p.get_candles("AAPL", "1d", 2)
    assert [x.close for x in c] == [1.5, 2.5] and c[0].ts.tzinfo is not None


def test_oanda_only_complete_candles():
    body = {
        "candles": [
            {
                "time": "2024-01-02T10:00:00.000000000Z",
                "complete": True,
                "volume": 5,
                "bid": {"o": "1.1", "h": "1.2", "l": "1.0", "c": "1.15"},
            },
            {
                "time": "2024-01-02T10:05:00.000000000Z",
                "complete": False,
                "volume": 1,
                "bid": {"o": "1.15", "h": "1.2", "l": "1.1", "c": "1.12"},
            },
        ]
    }
    p = OandaProvider(
        "k", client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    )
    c = p.get_candles("EURUSD", "5m", 10)
    assert len(c) == 1 and c[0].ts == datetime(2024, 1, 2, 10, 0, tzinfo=UTC)
    assert parse_rfc3339("2024-01-02T10:05:00Z").minute == 5
