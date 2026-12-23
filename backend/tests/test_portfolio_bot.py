from app.services import portfolio_bot as P


def test_combine_empty():
    out = P.combine({"n": 0}, {"n": 0}, {"n": 0})
    assert out["n"] == 0
    assert out["portfolio_sum_pct"] is None
    assert "nema" in out["text"]


def test_combine_sleeves_and_equal_weight():
    out = P.combine({"n": 4, "total_r": 2.0}, {"n": 1, "sum_pct": 1.5}, {"n": 3, "sum_pct": 0.9})
    pcts = {s["key"]: s["sum_pct"] for s in out["sleeves"]}
    assert pcts["crypto_trend"] == 2.0 * P.TREND_RISK_PCT
    assert pcts["carry"] == 1.5
    assert out["n"] == 8
    assert abs(out["portfolio_sum_pct"] - (0.5 + 1.5 + 0.9) / 3) < 1e-12
    assert "premalo" in out["text"]


def test_backtest_report_shape():
    bt = P.backtest()
    if bt is None:  # report not generated in this checkout
        return
    keys = {r["key"] for r in bt["rows"]}
    assert {"crypto_trend", "carry", "rsi2_ndx", "portfolio"} <= keys
    assert all("annual_pct" in r for r in bt["rows"])


def test_plan_realistic_and_scales():
    stats = {
        "crypto_trend": {"annual_pct": 7.2},
        "carry": {"annual_pct": 5.9},
        "rsi2_ndx": {"annual_pct": 5.0},
        "portfolio": {"annual_pct": 6.4, "max_dd_pct": -3.4},
    }
    p = P.plan(stats)
    real = {s["key"]: s["realistic_pct"] for s in p["sleeves"]}
    assert real["carry"] == 0.0 and real["crypto_trend"] == 7.2
    s2 = next(s for s in p["scales"] if s["k"] == 2.0)
    assert abs(s2["backtest_pct"] - 12.8) < 1e-9
    assert abs(s2["realistic_pct"] - 2 * (7.2 + 0 + 5.0) / 3) < 1e-9
    assert abs(s2["max_dd_pct"] + 6.8) < 1e-9
    assert P.plan(None) is None
    assert P.plan({"carry": {"annual_pct": 1}}) is None


def test_today_actions():
    rsi = {
        "markets": [
            {"status": "ok", "name": "US100", "pending_entry": {"signal_date": "2026-12-09"}},
            {"status": "ok", "name": "US500", "open": {"entry_date": "2026-12-01"}, "exit_signal": True},
            {"status": "nema podataka"},
        ]
    }
    carry = {"coins": {"BTC": {"on": True, "apy7": 0.12}, "ETH": {"on": False}}}
    dvol = {"markets": [{"status": "ok", "symbol": "BTC", "open": None}]}
    out = P.today({"open": 2}, carry, rsi, dvol)
    tones = [(o["market"], o["tone"]) for o in out]
    assert ("US100", "buy") in tones and ("US500", "sell") in tones
    assert ("BTC", "hold") in tones and ("ETH", "none") in tones
    assert out[-1]["tone"] == "hold" and "2 otvorenih" in out[-1]["action"]
    assert "12.0 %" in next(o["action"] for o in out if o["market"] == "BTC" and "funding" in o["action"])
