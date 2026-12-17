"""Kvantitativne financije + Fundamentalna analiza: engines on synthetic data with known answers, and the API."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from engine import events as E
from engine import orderflow as OF
from engine import pairs as PR
from engine import quant as Q


def _ou_pair(n: int = 1500, theta: float = 0.1, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = np.cumsum(rng.normal(0, 0.01, n))
    s = np.zeros(n)
    for t in range(1, n):
        s[t] = s[t - 1] - theta * s[t - 1] + rng.normal(0, 0.004)
    return 0.5 + 1.3 * x + s, x


def test_pairs_detects_cointegration_and_half_life():
    y, x = _ou_pair()
    r = PR.analyse(y, x, 0.0001, 0.0001)
    assert r["tests"]["cointegration"]["stat"] < PR.EG_CV["1%"]
    assert r["tests"]["cointegration"]["hedge_ratio"] == pytest.approx(1.3, abs=0.05)
    # theoretical half-life of an AR(1) with phi = 0.9: -ln2/ln(0.9) ~ 6.6 days
    assert 4 < r["tests"]["half_life"]["train_days"] < 10
    assert r["oos"]["n"] >= 5 and r["verdict"] in ("ISPLATIVO (NEPOTVRĐENO)", "STATISTIČKI DA, TRGOVINSKI NE")


def test_pairs_rejects_independent_random_walks():
    rng = np.random.default_rng(3)
    rejected = 0
    for _ in range(20):
        y, x = np.cumsum(rng.normal(0, 0.01, 1000)), np.cumsum(rng.normal(0, 0.01, 1000))
        r = PR.analyse(y, x)
        rejected += not r["passed"]
    assert rejected >= 18
    assert PR.analyse(np.zeros(10), np.zeros(10))["ok"] is False  # too short -> explained, not computed


def test_adf_and_variance_ratio():
    rng = np.random.default_rng(1)
    rw = np.cumsum(rng.normal(0, 1, 3000))
    ar = np.zeros(3000)
    for t in range(1, 3000):
        ar[t] = 0.5 * ar[t - 1] + rng.normal()
    assert PR.adf(rw)["stat"] > PR.ADF_CV["5%"]
    assert PR.adf(ar)["stat"] < PR.ADF_CV["1%"]
    assert abs(Q.variance_ratio(rw, 5)["z"]) < 2.5
    v = Q.variance_ratio(ar, 5)
    assert v["vr"] < 0.6 and v["z"] < -5


def test_holding_profile_is_descriptive():
    lp = np.log(100) + np.arange(1000) * 0.0004  # steady 10 %/yr drift, no noise
    p = PR.holding_profile(lp)
    one_year = next(h for h in p["horizons"] if h["horizon"] == "1 god")
    assert one_year["median_pct"] == pytest.approx((math.exp(0.0004 * 252) - 1) * 100, abs=0.2)
    assert one_year["positive"] == 1.0
    assert p["horizons"][-1]["n_indep"] in (0, 1, 2)  # 2 years on 4 years of data -> few independent windows


def test_deflated_sharpe_and_kelly():
    assert Q.kelly(0.4, 1.0) == 0.0  # negative edge -> do not bet
    assert Q.kelly(0.6, 1.0) == pytest.approx(0.2)
    sr0 = Q.expected_max_sharpe(1000, 0.1)
    assert 0.25 < sr0 < 0.4
    d = Q.deflated_sharpe(sr0, 50, 0.0, 3.0, 1000, 0.1)
    assert d["dsr"] == pytest.approx(0.5, abs=0.02)  # exactly the luck threshold -> 50 %


def test_hawkes_recovers_clustering():
    rng = np.random.default_rng(5)
    mu, alpha, beta, horizon = 0.2, 0.6, 1.2, 4000.0
    t, times, lam_ex = 0.0, [], 0.0
    while t < horizon:  # Ogata thinning
        lam_bar = mu + lam_ex
        w = rng.exponential(1 / lam_bar)
        lam_ex *= math.exp(-beta * w)
        t += w
        if rng.uniform() * lam_bar <= mu + lam_ex and t < horizon:
            times.append(t)
            lam_ex += alpha
    fit = Q.hawkes_fit(np.array(times), horizon)
    assert fit["branching"] == pytest.approx(0.5, abs=0.12)
    assert fit["loglik"] > fit["loglik_poisson"]


def test_rolling_z_is_causal():
    x = np.random.default_rng(2).normal(size=600)
    z1 = OF.rolling_z(x)
    x2 = x.copy()
    x2[400:] = 100  # future changes must not alter earlier values
    z2 = OF.rolling_z(x2)
    assert np.allclose(z1[:400], z2[:400], equal_nan=True)


def test_footprint_bid_ask_poc_imbalance():
    T = 1_700_000_000_000
    trades = [
        {"p": "100.0", "q": "1", "T": T, "m": True},  # seller hits bid at 100
        {"p": "100.5", "q": "5", "T": T + 1000, "m": False},  # buyer lifts ask at 100.5
        {"p": "100.5", "q": "2", "T": T + 2000, "m": False},
        {"p": "101.0", "q": "1", "T": T + 3000, "m": True},
    ]
    fp = OF.footprint(trades, bar_seconds=300, tick=0.5)
    b = fp["bars"][0]
    row = {r["price"]: r for r in b["rows"]}
    assert row[100.5]["ask"] == 7 and row[100.0]["bid"] == 1
    assert b["delta"] == pytest.approx(7 - 2)
    assert b["poc"] == 100.5 and fp["profile"]["poc"] == 100.5
    assert row[100.5]["buy_imb"]  # 7 >= 3 x bid one level below (1)


def _minute_df(t0: pd.Timestamp, path: dict[int, float], base: float = 1.1) -> pd.DataFrame:
    idx = pd.date_range(t0 - pd.Timedelta(minutes=40), t0 + pd.Timedelta(minutes=70), freq="1min")
    close = []
    for ts in idx:
        k = int((ts - t0).total_seconds() // 60) + 1  # bar opening at ts ends at minute k
        keys = [m for m in path if m <= k]
        close.append(base * (1 + path[max(keys)] / 100) if keys else base)
    c = np.array(close)
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)


def test_event_reversal_pattern_and_window():
    t0 = pd.Timestamp("2025-06-11 12:30", tz="UTC")
    # +0.2 % spike in the first minutes, back below the pre-release level by minute 30
    df = _minute_df(t0, {1: 0.20, 3: 0.25, 10: 0.05, 25: -0.10})
    r = E.analyse_event(df, t0, "cpi", 1)
    assert r is not None
    assert r.direction == 1 and r.pattern == "A"
    assert r.rr is not None and r.rr > 1
    assert r.car[30] == pytest.approx(100 * math.log(1 - 0.001), abs=1e-6)
    assert r.trades["blijedi_30"] > 0 > r.trades["prati_30"]


def test_event_continuation():
    t0 = pd.Timestamp("2025-06-11 12:30", tz="UTC")
    df = _minute_df(t0, {1: -0.10, 4: -0.15, 20: -0.30})
    r = E.analyse_event(df, t0, "nfp", 1)
    assert r is not None and r.direction == -1 and r.pattern == "C"


def test_group_events_priority_and_proxy_surprise():
    g = E.group_events(
        {
            "claims": ["2025-01-10T13:30:00+00:00"],
            "nfp": ["2025-01-10T13:30:00+00:00"],
            "core_cpi": ["2025-01-15T13:30:00+00:00"],
            "cpi": ["2025-01-15T13:30:00+00:00"],
        }
    )
    assert [k for _, k, _ in g] == ["nfp", "cpi"]
    vals = [
        (f"20{y:02d}-{m:02d}-01", 100 * 1.002 ** (i + (i % 3)))
        for i, (y, m) in enumerate((y, m) for y in range(20, 23) for m in range(1, 13))
    ]
    s = E.proxy_surprises(vals)
    first_z = [k for k, v in s.items() if v["z"] is not None][0]
    assert first_z >= "2021-01"  # needs 12 earlier surprises (min_hist) before a Z exists
    assert E.reference_month(pd.Timestamp("2025-03-12 12:30", tz="UTC")) == "2025-02"


def test_surprise_model_ols_hc3():
    rng = np.random.default_rng(0)
    z = rng.normal(size=60)
    rows = [(float(a), float(0.1 * a + rng.normal(0, 0.02))) for a in z]
    m = E.surprise_model(rows)
    assert m["beta"] == pytest.approx(0.1, abs=0.02) and m["oos_accuracy"] > 0.8
    assert E.surprise_model(rows[:5])["ok"] is False


# ------------------------------------------------------------------ API
def test_api_pairs_holding_fundamental(client, monkeypatch):
    from app.services import quant as QS

    y, x = _ou_pair(800)
    idx = pd.date_range("2022-01-03", periods=800, freq="B")

    def fake(_db, sym):
        if sym == "NOPE":
            return {"error": "NOPE: nepoznat instrument"}
        return {
            "series": pd.Series(y if sym == "AAA" else x, index=idx),
            "source": "test",
            "asset_class": "fx",
            "demo": False,
        }

    monkeypatch.setattr(QS, "daily_log_prices", fake)
    r = client.post("/api/quant/pairs", json={"a": "AAA", "b": "BBB"}).json()
    assert r["ok"] and r["tests"]["cointegration"]["p"] in ("< 1 %", "< 5 %")
    assert r["disclaimer"].startswith("Informativno") and r["explain"]
    assert client.post("/api/quant/pairs", json={"a": "AAA", "b": "AAA"}).status_code == 400
    assert client.post("/api/quant/pairs", json={"a": "AAA", "b": "NOPE"}).json()["ok"] is False
    h = client.get("/api/quant/holding/AAA").json()
    assert h["ok"] and h["horizons"][0]["horizon"] == "1 mj"
    fp = client.get("/api/quant/footprint/EURUSD").json()
    assert fp["ok"] is False and "nema podataka" in fp["error"]  # FX has no trade-level order flow
    fa = client.get("/api/fundamental").json()
    assert "instruments" in fa and "live" in fa
    bad = client.post("/api/fundamental/forecasts", files={"file": ("f.csv", b"x,y\n1,2", "text/csv")})
    assert bad.status_code == 400
    ok = client.post(
        "/api/fundamental/forecasts",
        files={"file": ("f.csv", b"date,actual,forecast,event\n2025-06-11,0.1,0.2,cpi\n", "text/csv")},
    )
    assert ok.json() == {"added": 1, "total": 1}
    assert client.get("/api/fundamental").json()["forecasts"]["n"] == 1


def test_fx_cross_from_usd_legs(monkeypatch):
    from app.services import quant as QS

    idx = pd.date_range("2024-01-01", periods=3)
    legs = {"DEXUSEU": [1.10, 1.12, 1.08], "DEXSZUS": [0.90, 0.88, 0.92]}  # USD per EUR, CHF per USD
    monkeypatch.setattr(QS, "_fred", lambda sid, **_: pd.Series(legs[sid], index=idx))
    eurchf = np.exp(QS.fx_series("EURCHF"))
    assert eurchf.iloc[0] == pytest.approx(1.10 * 0.90)
    usdchf = np.exp(QS.fx_series("USDCHF"))
    assert usdchf.iloc[2] == pytest.approx(0.92)
    assert QS.fx_series("EURXXX") is None


def test_index_close_uses_fred_daily_close(monkeypatch):
    """US indices have no free live source; without MT5 they show the FRED daily close instead of DEMO."""
    import pandas as pd

    from app.services import quant as QS

    s = pd.Series([5000.0, 5050.0], index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    monkeypatch.setattr(QS, "_fred", lambda sid, **_: s if sid == "SP500" else pd.Series(dtype=float))
    got = QS.index_close("us500")
    assert got == {"price": 5050.0, "prev": 5000.0, "date": "2026-12-11", "source": "FRED SP500 (dnevno zatvaranje)"}
    assert QS.index_close("US100") is None  # FRED gave too little data -> no invented price
    assert QS.index_close("EURUSD") is None
