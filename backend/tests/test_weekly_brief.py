from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.models import NewsItem
from app.services import weekly_brief as W


def _daily(n=200, start=1.10, step=0.001):
    t0 = datetime(2026, 6, 1, tzinfo=UTC)
    c = [start + i * step for i in range(n)]
    return {
        "t": [t0 + timedelta(days=i) for i in range(n)],
        "c": c,
        "h": [x + 0.002 for x in c],
        "l": [x - 0.002 for x in c],
        "src": "test",
        "ohlc": True,
    }


def _assess(rec, total, reasons=("ECB jastrebovski",)):
    return {
        "rec": rec,
        "total": total,
        "confidence": "srednja",
        "components": {"macro": total, "micro": None, "news": 0.5, "cot": None},
        "reasons": [{"text": r} for r in reasons],
        "price": None,
    }


def test_metrics_levels_and_changes():
    m = W.metrics(_daily())
    assert m["price"] > m["month_lo"] and m["month_hi"] >= m["week_hi"]
    assert m["week_chg"] > 0 and m["mom20"] > 0 and m["mom126"] > 0
    assert m["vol"] is not None and m["vol"] > 0


def test_element_card_says_buy_or_sell_with_plan():
    inst = SimpleNamespace(symbol="EURUSD", name="Euro / Dolar", asset_class="fx", currency="USD")
    m = W.metrics(_daily())
    ev = [{"ccy": "EUR", "central_bank": True, "title": "Main Refinancing Rate"}]
    buy = W.element_card(inst, _assess("KUPI", 1.1), m, ev)
    assert buy["bias"] == "BUY" and buy["bias_hr"].startswith("BUY")
    assert "rasta" in buy["headline"] and "Kupnju" in buy["plan"]
    assert any("ECB" in r for r in buy["risk"])
    sell = W.element_card(inst, _assess("PRODAJ", -1.0), m, [])
    assert sell["bias"] == "SELL" and "Prodaju" in sell["plan"]
    flat = W.element_card(inst, _assess("DRZI", 0.1), None, [])
    assert flat["bias"] == "NEUTRAL" and flat["plan"] is None and flat["levels"] is None


def test_rank_by_horizon_never_lists_neutral_or_short_investments():
    def card(sym, cls, rec, total):
        inst = SimpleNamespace(symbol=sym, name=sym, asset_class=cls, currency="USD")
        return W.element_card(inst, _assess(rec, total), W.metrics(_daily()), [])

    cards = [
        card("EURUSD", "fx", "KUPI", 1.0),
        card("AUDJPY", "fx", "PRODAJ", -1.5),
        card("AAPL", "stock", "KUPI", 0.9),
        card("GBPUSD", "fx", "DRZI", 0.2),
    ]
    ms = {c["symbol"]: W.metrics(_daily()) for c in cards}
    swing = W.rank(cards, ms, "swing")
    assert [c["symbol"] for c in swing][:1] == ["EURUSD"]  # uptrend agrees with BUY, the SELL fights it
    assert "GBPUSD" not in [c["symbol"] for c in swing]
    intraday = W.rank(cards, ms, "intraday")
    assert "AAPL" not in [c["symbol"] for c in intraday]
    invest = W.rank(cards, ms, "invest")
    assert [c["symbol"] for c in invest] == ["AAPL"]  # long only, no FX
    assert W.rank(cards, {}, "swing") == []  # no real prices -> nothing invented


def test_calendar_week_flags_central_banks(db):
    now = datetime.now(UTC)
    db.add_all(
        [
            NewsItem(
                dedup_key="a",
                kind="CALENDAR",
                title="GBP: Official Bank Rate",
                source="Forex Factory",
                symbols=["MACRO", "GBP"],
                impact="high",
                published_at=now + timedelta(hours=1),
            ),
            NewsItem(
                dedup_key="b",
                kind="CALENDAR",
                title="USD: Retail Sales m/m",
                source="Forex Factory",
                symbols=["MACRO", "USD"],
                impact="high",
                published_at=now + timedelta(hours=2),
            ),
            NewsItem(
                dedup_key="c",
                kind="CALENDAR",
                title="USD: Low thing",
                source="Forex Factory",
                symbols=["MACRO", "USD"],
                impact="medium",
                published_at=now + timedelta(hours=2),
            ),
        ]
    )
    db.commit()
    ev = W.calendar_week(db, now)
    assert [e["ccy"] for e in ev] == ["GBP", "USD"]
    assert ev[0]["central_bank"] and not ev[1]["central_bank"]
    assert ev[0]["title"] == "Official Bank Rate" and ev[0]["day"] in W.DAYS_HR


def test_brief_endpoint_without_real_prices(client, monkeypatch):
    from app.services import quant as QS

    def no_fred(sid, **_):
        raise ValueError("offline")

    monkeypatch.setattr(QS, "_fred", no_fred)
    r = client.get("/api/news-desk/brief?horizon=intraday&symbol=EURUSD")
    assert r.status_code == 200
    d = r.json()
    assert d["horizon"] == "intraday" and set(d["horizons"]) == {"intraday", "swing", "invest"}
    assert d["focus"] == []  # DEMO prices are never ranked
    assert d["selected"]["symbol"] == "EURUSD" and d["selected"]["bias"] in ("BUY", "SELL", "NEUTRAL")
    assert "nije financijski savjet" in d["note"]
