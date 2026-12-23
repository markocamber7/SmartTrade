import httpx
import pytest

from app.services import cot as COT
from app.services import crypto_fund as CF
from app.services import news_desk as N


def _row(long, short, oi, d):
    return {
        "noncomm_positions_long_all": str(long),
        "noncomm_positions_short_all": str(short),
        "open_interest_all": str(oi),
        "report_date_as_yyyy_mm_dd": f"2026-{d}T00:00:00.000",
    }


def test_cot_score_relative_to_own_history():
    rows = [_row(80, 20, 100, "11-24")] + [_row(50 + (i % 3), 50, 100, f"{(i % 11) + 1:02d}-01") for i in range(51)]
    s = COT.score_series(rows)
    assert s["net_pct"] == pytest.approx(0.6)
    assert s["z"] == 2.0  # far above its usual positioning (clipped)
    assert COT.score_series(rows[:5]) is None


def test_cot_symbol_mapping_and_sign():
    data = {
        "contracts": {
            "097741": {"date": "2026-11-24", "net_pct": 0.3, "change_4w": 0.1, "z": 1.5},
            "088691": {"date": "2026-11-24", "net_pct": 0.4, "change_4w": 0.0, "z": -0.5},
        }
    }
    assert COT.for_symbol("USDJPY", data)[0] == -1.5  # yen longs are bearish for USD/JPY
    assert COT.for_symbol("XAUUSD", data)[0] == -0.5
    assert COT.for_symbol("AAPL", data) == (None, [])


def test_cot_fetch_uses_public_api():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        return httpx.Response(200, json=[_row(1, 1, 10, "11-24")])

    rows = COT.fetch("088691", httpx.Client(transport=httpx.MockTransport(handler)))
    assert rows and "publicreporting.cftc.gov" in seen["url"] and "088691" in seen["url"]


def test_crypto_fundamentals_score():
    big = {
        "market_cap": 1e12,
        "total_volume": 3e10,
        "market_cap_rank": 1,
        "circulating_supply": 19.8e6,
        "total_supply": 21e6,
    }
    sc, why = CF.score_coin(big)
    assert sc == 1.0 and any("rang" in w for w in why)
    small = {
        "market_cap": 1e8,
        "total_volume": 1e6,
        "market_cap_rank": 120,
        "circulating_supply": 3e8,
        "total_supply": 1e9,
    }
    assert CF.score_coin(small)[0] == -2.0  # small, illiquid, heavy dilution
    assert CF.score_coin({"market_cap": None}) == (None, [])


def test_gold_macro_uses_real_yields_and_dollar():
    m = {
        "series": {
            "DGS2": {"last": 4.0, "chg20": 0.0, "date": "x"},
            "DFII10": {"last": 2.0, "chg20": 0.25, "date": "x"},
            "DTWEXBGS": {"last": 102.0, "chg20": 2.0, "date": "x"},
        }
    }
    sc, why = N.macro_score("metal", "XAUUSD", m)
    assert sc == pytest.approx(-1.0)  # real yields +25 bp → -1, dollar +2 % → -1
    assert any("dolar" in w for w in why)


def test_default_weights_include_cot():
    assert set(N.DEFAULT_WEIGHTS) == {"macro", "micro", "news", "cot"}
    assert N.combine({"macro": None, "micro": None, "news": None, "cot": 2.0}, N.DEFAULT_WEIGHTS) == 2.0


def test_fred_uses_official_api_with_key(monkeypatch):
    from app.core import state

    monkeypatch.setattr(state, "get", lambda k, d=None: None)
    monkeypatch.setattr(state, "put", lambda k, v: None)
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "fred_api_key", "SECRETKEY")
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        obs = [{"date": f"2026-01-{i + 1:02d}", "value": str(4.0 + i * 0.01)} for i in range(25)]
        return httpx.Response(200, json={"observations": obs})

    out = N.macro_inputs(httpx.Client(transport=httpx.MockTransport(handler)))
    assert out["via"] == "api" and all("api.stlouisfed.org" in u for u in seen)
    assert out["series"]["DGS2"]["chg20"] == pytest.approx(0.20)


def test_fred_error_never_leaks_key(monkeypatch):
    from app.core import state

    monkeypatch.setattr(state, "get", lambda k, d=None: None)
    monkeypatch.setattr(state, "put", lambda k, v: None)
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "fred_api_key", "SECRETKEY")
    out = N.macro_inputs(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, text="bad"))))
    assert out["error"] and "SECRETKEY" not in out["error"]


def test_macro_uses_10y_when_fred_did_not_give_the_2y():
    m = {"series": {"DGS10": {"last": 4.2, "chg20": 0.25}, "DFII10": {"last": 1.9, "chg20": 0.1}}}
    sc, why = N.macro_score("index", "US500", m)
    assert sc == pytest.approx(-0.5) and "DGS10" in why[0] and any("DGS2" in w for w in why)
    sc, why = N.macro_score("crypto", "BTCUSDT", {"series": {"DFII10": {"last": 1.9, "chg20": -0.25}}})
    assert sc == pytest.approx(0.5) and "DFII10" in why[0]
    assert N.macro_score("metal", "XAUUSD", {"series": {"DFII10": {"last": 1.9, "chg20": 0.25}}})[0] == pytest.approx(
        -1
    )


def test_crypto_fundamentals_keep_last_good_numbers_on_failure():
    from app.core import state

    state.put("crypto_fund", {"at": "2026-12-20T00:00:00+00:00", "coins": {"BTC": {"market_cap": 1}}, "error": None})

    def boom(_req):
        return httpx.Response(429)

    out = CF.refresh(httpx.Client(transport=httpx.MockTransport(boom)))
    assert out["coins"] == {"BTC": {"market_cap": 1}} and out["at"].startswith("2026-12-20")
    assert out["error"] and out["failed_at"]
    state.put("crypto_fund", None)


def test_etf_crypto_metal_get_fundamentals_in_scanner(db, monkeypatch):
    """Kandidati: ETFs, crypto and gold get a fundamental score from FRED macro / COT / news, not 'nema podataka'."""
    from app.models import Instrument
    from app.services import news_desk, scanner

    macro = {"series": {"DGS2": {"last": 4.0, "chg20": -0.3, "date": "2026-12-18"}}}
    monkeypatch.setattr(news_desk, "macro_inputs", lambda fetch=False: macro)
    for sym, cls in (("SPY", "etf"), ("XAUUSD", "metal"), ("BTCUSDT", "crypto")):
        inst = Instrument(symbol=sym, name=sym, asset_class=cls)
        sc, why = news_desk.class_fundamentals(db, inst)
        assert sc is not None and sc > 0 and why[0].startswith("makro +")
    db.add(Instrument(symbol="SPY", name="SPDR S&P 500 ETF", asset_class="etf"))
    db.commit()
    r = scanner.scan_symbol(db, db.get(Instrument, "SPY"), None)
    assert r["fundamental"]["score"] is not None and r["fundamental"]["score"] > 50
    assert r["agreement"] != "samo tehnika"


def test_vwce_trend_falls_back_to_vt(db, monkeypatch):
    from app.models import Instrument
    from app.services import scanner
    from app.services.market import SeriesResult

    real = scanner.get_series

    def fake(db_, sym, tf="1d", limit=400, **k):
        if sym == "VWCE":
            return SeriesResult(sym, [], "twelvedata", False, "no_data", "nema")
        return real(db_, sym, tf, limit, **k)

    monkeypatch.setattr(scanner, "get_series", fake)
    db.add_all(
        [
            Instrument(symbol="VWCE", name="VWCE", asset_class="etf", currency="EUR"),
            Instrument(symbol="VT", name="VT", asset_class="etf", in_watchlist=False),
        ]
    )
    db.commit()
    r = scanner.scan_symbol(db, db.get(Instrument, "VWCE"), None)
    assert r["technical"]["score"] is not None and r["technical"]["why"][0].startswith("trend prema VT")
    assert "trend prema VT" in r["price_source"]
