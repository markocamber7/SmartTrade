"""Dubinska analiza: maths, options parsing (mocked Deribit), order-flow profile, endpoint."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
import pandas as pd

from app.services import deep as D
from app.services.providers.base import CandleDTO


def test_touch_and_first_hit_probabilities():
    assert D.touch_prob(100, 100, 0.01, 5) == 1.0
    p_near, p_far = D.touch_prob(100, 101, 0.01, 5), D.touch_prob(100, 105, 0.01, 5)
    assert p_near is not None and p_far is not None and 1 > p_near > p_far > 0
    assert D.touch_prob(100, 101, 0.01, 21) > p_near  # more time → more likely
    assert abs(D.up_first(100, 90, 100 * 100 / 90) - 0.5) < 1e-9  # symmetric in log space
    assert D.up_first(100, 101, 102) is None


def test_ranges_and_binomial():
    r = D.ranges(100, 0.01)
    assert [x["days"] for x in r] == [1, 5, 21, 63]
    assert r[1]["s1_hi"] == 100 * math.exp(0.01 * math.sqrt(5))
    assert D.binom_p(50, 100, 0.5) > 0.999
    assert D.binom_p(70, 100, 0.5) < 0.001


def test_level_reaction_on_random_walk_is_not_significant():
    rng = np.random.default_rng(3)
    lp = np.cumsum(rng.normal(0, 0.01, 1500))
    r = D.level_reaction(lp)
    assert r["ok"] and r["low"]["n"] > 20 and r["high"]["n"] > 20
    assert 0 <= r["low"]["up"] <= 1


def test_candle_profile_volume_and_tpo():
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    cs = [CandleDTO(t0 + timedelta(hours=i), 100, 101 + (i % 3), 99 - (i % 2), 100, 10.0) for i in range(50)]
    vp = D.candle_profile(cs)
    assert vp["kind"] == "volumen" and vp["val"] <= vp["poc"] <= vp["vah"]
    cs0 = [CandleDTO(c.ts, c.open, c.high, c.low, c.close, 0.0) for c in cs]
    assert D.candle_profile(cs0)["kind"].startswith("vrijeme na cijeni")
    assert D.location(200, vp)[0] == 1 and D.location(1, vp)[0] == -1 and D.location(vp["poc"], vp)[0] == 0


def _opt_rows(exp: str) -> list[dict]:
    rows = []
    for k, c, p in ((90000, 100, 900), (95000, 300, 500), (100000, 800, 200), (110000, 1200, 10)):
        rows.append({"instrument_name": f"BTC-{exp}-{k}-C", "open_interest": c, "underlying_price": 98000})
        rows.append({"instrument_name": f"BTC-{exp}-{k}-P", "open_interest": p, "underlying_price": 98000})
    return rows


def test_options_summary_and_mocked_deribit():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    exp = (now + timedelta(days=10)).strftime("%d%b%y").upper()
    s = D.options_summary(_opt_rows(exp), 98000, now=now)
    assert s["ok"] and s["call_wall"] == 110000 and s["put_wall"] == 90000
    assert s["max_pain"] in (95000, 100000)
    assert abs(s["pcr"] - 1610 / 2400) < 1e-9
    expired = D.options_summary(_opt_rows((now - timedelta(days=2)).strftime("%d%b%y").upper()), 98000, now=now)
    assert not expired["ok"]

    exp2 = (datetime.now(UTC) + timedelta(days=10)).strftime("%d%b%y").upper()

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.params["currency"] == "BTC" and req.url.params["kind"] == "option"
        return httpx.Response(200, json={"result": _opt_rows(exp2)})

    o = D.deribit_options("BTC", 98000, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert o["ok"] and o["source"].startswith("Deribit")
    bad = D.deribit_options(
        "BTC", 98000, client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    )
    assert not bad["ok"] and "nije dostupan" in bad["why"]


def test_options_view_honest_when_no_free_source():
    v = D.options_view("EURUSD", 1.1)
    assert v["available"] is False and v["dir"] is None and "nisu javno dostupni" in v["why"]


def _fake_prices(monkeypatch):
    from app.services import quant as QS

    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2023-01-02", periods=700)
    lp = pd.Series(np.log(1.08) + np.cumsum(rng.normal(0, 0.005, len(idx))), index=idx)
    monkeypatch.setattr(
        QS, "daily_log_prices", lambda db, s: {"series": lp, "source": "test", "asset_class": "fx", "demo": False}
    )


def test_deep_endpoint_eurusd(client, monkeypatch):
    _fake_prices(monkeypatch)
    r = client.get("/api/fundamental/deep/EURUSD")
    assert r.status_code == 200, r.text
    d = r.json()
    assert set(d["pillars"]) == {"macro", "options", "orderflow"}
    assert d["pillars"]["options"]["available"] is False
    assert d["agreement"]["all"] is False  # options missing → never "all 3 agree"
    assert d["stats"]["sigma_d_pct"] > 0 and len(d["stats"]["ranges"]) == 4
    assert d["levels"] and all("touch_5d" in lv for lv in d["levels"])
    assert d["synthesis"]["short"]["word"] in ("GORE", "DOLJE", "NEUTRALNO")
    assert "nisu zasebno backtestirana" in d["note"] and "nije financijski savjet" in d["note"]
    assert d["validated"] is False
    assert any("USD" in h for h in d["pillars"]["macro"]["how"])
    assert client.get("/api/fundamental/deep/NEPOSTOJI").status_code == 404


def test_deep_endpoint_btc_with_options(client, monkeypatch):
    _fake_prices(monkeypatch)
    exp = (datetime.now(UTC) + timedelta(days=10)).strftime("%d%b%y").upper()
    monkeypatch.setattr(
        D,
        "deribit_options",
        lambda cur, price, client=None: {**D.options_summary(_opt_rows(exp), price), "source": "Deribit (javni API)"},
    )
    d = client.get("/api/fundamental/deep/BTCUSDT").json()
    o = d["pillars"]["options"]
    assert o["available"] and o["ok"] and o["dir"] in (-1, 0, 1) and o["why"]
    assert any(lv["name"] == "Call zid" for lv in d["levels"])
