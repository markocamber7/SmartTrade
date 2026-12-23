"""Presjek tržišta: weekly note built from the app's own data (no network, no invented numbers)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from app.services import presjek as P
from app.services.providers.base import CandleDTO

T0 = datetime(2026, 11, 1, tzinfo=UTC)


def _c(rows, step):
    return [CandleDTO(T0 + timedelta(seconds=i * step), o, h, lo, c, 0.0) for i, (o, h, lo, c) in enumerate(rows)]


def test_week_title_and_weekend_means_next_week():
    assert P.this_week(date(2026, 12, 23)) == date(2026, 12, 21)
    assert P.week_title(date(2026, 12, 21)) == "PRESJEK TRŽIŠTA | 21.–25. prosinca"
    sat = P.this_week(date(2026, 12, 26))
    assert sat == date(2026, 12, 28) and P.week_key(sat) == "2026-W53"
    assert P.week_title(sat) == "PRESJEK TRŽIŠTA | 28. prosinca – 1. siječnja"


def test_week_section_lists_holidays_and_skips_demo_events():
    ev = [
        {"date": "2026-12-23", "day": "Sri", "hhmm": "14:30", "ccy": "USD", "title": "Core PCE m/m", "is_demo": False},
        {"date": "2026-12-23", "day": "Sri", "hhmm": "14:30", "ccy": "USD", "title": "CPI (DEMO)", "is_demo": True},
    ]
    w = P.week_section(ev, date(2026, 12, 21))
    assert w["head"].startswith("Praznični tjedan")
    assert any("Božić" in h for h in w["holidays"])
    assert w["events"] == ["SRI 23.12. u 14:30 – USD Core PCE m/m"]


def test_usd_section_from_fred_and_missing_data():
    assert "nema podataka" in P.usd_section({"series": {}})["text"]
    s = {
        "DTWEXBGS": {"last": 121.0, "chg20": 2.0, "date": "2026-12-18"},
        "DGS2": {"last": 4.4, "chg20": 0.25, "date": "2026-12-18"},
        "DGS10": {"last": 4.98, "chg20": 0.1, "date": "2026-12-18"},
    }
    u = P.usd_section({"series": s})
    assert u["tone"] == 2 and u["text"].startswith("USD jača") and "US10Y 4,98 %" in u["text"]


def _setup_sell(monkeypatch):
    from app.services import analysis, bias_context

    # H4: price falls, leaves a bearish gap above (1.0950–1.0970), then keeps drifting lower
    h4 = [(1.1000 - i * 0.0002, 1.1003 - i * 0.0002, 1.0996 - i * 0.0002, 1.0998 - i * 0.0002) for i in range(20)]
    h4 += [(1.0962, 1.0970, 1.0955, 1.0957), (1.0957, 1.0958, 1.0935, 1.0937), (1.0937, 1.0950, 1.0925, 1.0930)]
    h4 += [(1.0930 - i * 0.0001, 1.0934 - i * 0.0001, 1.0925 - i * 0.0001, 1.0928 - i * 0.0001) for i in range(6)]
    d = [(1.10, 1.105, 1.095, 1.10)] * 10 + [(1.10, 1.101, 1.085, 1.09)] * 5 + [(1.09, 1.095, 1.088, 1.093)] * 5
    ser = {"H4": _c(h4, 14400), "D": _c(d, 86400)}
    monkeypatch.setattr(analysis, "series_for", lambda db, sym: ser)
    rows = [{"tf": tf, "dir": -1, "notes": []} for tf in ("W", "D", "H4", "H1")]
    monkeypatch.setattr(bias_context, "context", lambda db, sym, side, ts: {"rows": rows})


def test_pair_card_sell_bias_with_zone_targets_and_invalidation(monkeypatch):
    _setup_sell(monkeypatch)
    inst = SimpleNamespace(symbol="EURUSD", name="Euro / Dolar", asset_class="fx")
    card = {"bias": "SELL", "why": ["ECB golubinji, Fed jastrebovski"], "headline": "x"}
    m = {"week_chg": -0.01, "week_lo": 1.088, "week_hi": 1.095, "month_lo": 1.078, "month_hi": 1.105}
    p = P.pair_card(None, inst, card, m)
    assert p["dir"] == -1 and p["tf_agree"] == 4 and "avoid" not in p
    assert p["zone"][0] > p["price"]  # sell zone is above price
    assert all(t["price"] < p["price"] for t in p["targets"]) and len(p["targets"]) == 2
    assert p["invalidation"] == p["zone"][1]
    t = P.card_text(p)
    assert t["head"] == "🇪🇺 EURUSD – SELL bias"
    assert any(line.startswith("Zona za prodaju") for line in t["lines"])
    assert any("na dnevnom zatvaranju ideja pada" in line for line in t["lines"])


def test_pair_card_avoids_when_technicals_and_fundamentals_disagree(monkeypatch):
    _setup_sell(monkeypatch)
    inst = SimpleNamespace(symbol="USDJPY", name="Dolar / Jen", asset_class="fx")
    p = P.pair_card(None, inst, {"bias": "BUY", "why": [], "headline": "x"}, None)
    assert p["avoid"] == "tehnika i fundamenti se ne slažu"


def test_weeks_are_stored_and_endpoint(client, tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    P.save({"key": "2026-W51", "title": "PRESJEK TRŽIŠTA | 14.–18. prosinca", "focus": []})
    d = client.get("/api/news-desk/presjek").json()
    assert d["title"].startswith("PRESJEK TRŽIŠTA") and d["rule"] and "nije financijski savjet" in d["note"]
    assert d["focus"] == []  # DEMO prices never make an idea
    assert d["key"] in d["weeks"] and "2026-W51" in d["weeks"]
    old = client.get("/api/news-desk/presjek", params={"week": "2026-W51"}).json()
    assert old["title"].endswith("14.–18. prosinca")
    assert client.get("/api/news-desk/presjek", params={"week": "2001-W01"}).status_code == 404
