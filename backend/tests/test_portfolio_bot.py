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
