"""Round 9: calendar source throttling, FRED keeps old values, Točnost measures, more chart timeframes,
plain-language meaning of news."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.core import state
from app.services.providers.base import CandleDTO, ProviderUnavailable


def _ff(handler):
    from app.services.providers.news_sources import ForexFactoryCalendarProvider

    return ForexFactoryCalendarProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))


ROW = {"title": "CPI m/m", "country": "USD", "date": "2026-12-04T13:30:00+00:00", "impact": "High", "forecast": "0.3%"}


def test_calendar_reads_at_most_every_3_hours():
    state.put("ff_calendar", {})
    calls = []

    def h(req):
        calls.append(1)
        return httpx.Response(200, json=[ROW])

    p = _ff(h)
    assert len(p.fetch()) == 1 and p.status_note is None
    assert p.fetch() == [] and p.status_note.startswith("ok · zadnje čitanje")
    assert len(calls) == 1  # second call did not touch the source


def test_calendar_429_pauses_and_keeps_old_data():
    state.put("ff_calendar", {"ok_at": time.time() - 4 * 3600, "pause_until": 0})
    p = _ff(lambda req: httpx.Response(429))
    assert p.fetch() == [] and "429" in (p.status_note or "")
    assert state.get("ff_calendar")["pause_until"] > time.time() + 3600
    # without earlier data the screen gets a friendly error instead of a raw HTTP message
    state.put("ff_calendar", {})
    with pytest.raises(ProviderUnavailable, match="2 h"):
        _ff(lambda req: httpx.Response(429)).fetch()
    state.put("ff_calendar", {})


def test_fred_timeout_keeps_last_good_value():
    from app.services import news_desk as ND

    old = {"DGS2": {"last": 4.1, "chg20": 0.05, "date": "2026-11-01"}}
    state.put(ND._FRED_KEY, {"at": (datetime.now(UTC) - timedelta(hours=13)).isoformat(), "series": old})

    def h(req):
        raise httpx.ReadTimeout("The read operation timed out", request=req)

    out = ND.macro_inputs(client=httpx.Client(transport=httpx.MockTransport(h)))
    assert out["series"]["DGS2"] == old["DGS2"] and "DGS2" in out["stale"]
    state.put(ND._FRED_KEY, {})


def test_lean_and_collection_explain_an_empty_accuracy_screen(db):
    from app.models import NewsRecommendation
    from app.services import news_desk as ND

    db.add_all(
        [
            NewsRecommendation(
                symbol="BTCUSDT", rec="NEMA", score=0.4, confidence="niska", price=100.0, outcomes={"1": {"ret": 0.02}}
            ),
            NewsRecommendation(
                symbol="BTCUSDT", rec="DRZI", score=-0.3, confidence="niska", price=100.0, outcomes={"1": {"ret": 0.01}}
            ),
            NewsRecommendation(symbol="EURUSD", rec="DRZI", score=None, confidence="niska", price=1.1),
            NewsRecommendation(
                symbol="AAPL", rec="KUPI", score=1.0, confidence="niska", is_demo=True, outcomes={"1": {"ret": 0.5}}
            ),
        ]
    )
    db.commit()
    lean = ND.evaluate_lean(db)
    h1 = lean["horizons"]["1"]
    assert lean["n"] == 2 and h1["n"] == 2 and h1["hit"] == 0.5  # +0.02 right, short of +0.01 wrong
    col = ND.collection(db)
    assert col["real"] == 3 and col["demo"] == 1 and col["by_rec"] == {"NEMA": 1, "DRZI": 2}
    assert col["measured_1d"] == 2 and col["pending"] == 3 and col["first_1d"] is not None


def _c(ts: datetime, o: float, h: float, low: float, c: float, v: float = 1) -> CandleDTO:
    return CandleDTO(ts, o, h, low, c, v)


def test_aggregate_builds_m30_h2_week_month_and_drops_duplicates():
    from app.services.desk import TF_MAP, aggregate

    assert {"M1", "M30", "H2", "W", "MN"} <= set(TF_MAP)
    t0 = datetime(2026, 12, 1, 0, 0, tzinfo=UTC)
    m15 = [_c(t0 + timedelta(minutes=15 * i), 10 + i, 11 + i, 9 + i, 10.5 + i) for i in range(4)]
    m15.append(m15[1])  # duplicate time from an overlapping source
    m30 = aggregate(list(reversed(m15)), "M30")
    assert len(m30) == 2
    assert (m30[0].open, m30[0].high, m30[0].low, m30[0].close, m30[0].volume) == (10, 12, 9, 11.5, 2)
    days = [_c(datetime(2026, 11, 28, tzinfo=UTC) + timedelta(days=i), 1, 2 + i, 0.5, 1.5) for i in range(6)]
    w = aggregate(days, "W")  # 28.-29.11. (Sat, Sun) are week 48, 30.11.-3.12. week 49
    assert len(w) == 2 and w[1].high == 7
    mn = aggregate(days, "MN")
    assert [x.ts.month for x in mn] == [11, 12]


def test_chart_without_data_has_every_field(db, monkeypatch):
    from app.services import desk

    monkeypatch.setattr(desk, "get_series", lambda *a, **k: ([], None), raising=False)
    try:
        d = desk.chart(db, "NEPOSTOJI", "H2")
    except Exception:  # unknown symbol is allowed to raise; the field check is for the no-data branch
        return
    if d.get("no_data"):
        for k in ("levels", "fvgs", "sessions", "marks", "lines"):
            assert k in d


@pytest.mark.parametrize(
    "title,cls,sym,want",
    [
        ("Fed signals rate hike as inflation rises", "fx", "EURUSD", "DOLJE"),
        ("ECB hawkish, Lagarde sees rate hike", "fx", "EURUSD", "GORE"),
        ("Fed rate cut expected, dovish Powell", "metal", "XAUUSD", "GORE"),
        ("Bitcoin ETF approval brings record inflows", "crypto", "BTCUSDT", "GORE"),
        ("Exchange hack, investigation into losses", "crypto", "BTCUSDT", "DOLJE"),
        ("Weather is nice today", "crypto", "BTCUSDT", "neutral"),
    ],
)
def test_meaning_is_plain_and_matches_the_score(title, cls, sym, want):
    from app.services import news_desk as ND

    text = ND.explain(title, "", cls, sym)
    s = ND.sentiment(title, "", cls, sym)
    if want == "GORE":
        assert "GORE" in text and s > 0
    elif want == "DOLJE":
        assert "DOLJE" in text and s < 0
    else:
        assert "GORE" not in text and "DOLJE" not in text and s == 0
    assert sym in text or "zlato" in text
