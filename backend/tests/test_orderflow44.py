"""Round 44: order flow features (causal), models, account rules, live-only model E (paper), API."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.services import orderflow44 as S
from lab import orderflow44 as L


def m1(n: int = 60 * 24 * 8, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2024-01-01", periods=n, freq="1min", tz="UTC")
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.001, n)))
    o = np.r_[c[0], c[:-1]]
    v = rng.uniform(1, 10, n)
    return pd.DataFrame(
        {
            "open": o,
            "high": np.maximum(o, c) * 1.0003,
            "low": np.minimum(o, c) * 0.9997,
            "close": c,
            "volume": v,
            "taker_buy": v * rng.uniform(0, 1, n),
        },
        index=idx,
    )


def test_m15_delta_and_daily_cvd():
    d = m1()
    f = L.features(d, flow=True)
    first = d.iloc[:15]
    assert np.isclose(f["delta"].iloc[0], 2 * first["taker_buy"].sum() - first["volume"].sum())
    day2 = f.index.floor("D") == f.index[0].floor("D") + pd.Timedelta(days=1)
    assert np.isclose(f.loc[day2, "cd"].iloc[0], f.loc[day2, "delta"].iloc[0])  # CVD restarts at 00:00 UTC


def test_features_are_causal():
    d = m1()
    full = L.features(d, flow=True)
    cut = L.features(d.iloc[: 60 * 24 * 6], flow=True)
    cols = ["swing_h", "swing_l", "fvg_b_lo", "hi24", "dz", "vwap", "poc"]
    a, b = full.loc[cut.index[:-4], cols], cut.iloc[:-4][cols]
    assert np.allclose(a.to_numpy(float), b.to_numpy(float), equal_nan=True)


def test_models_fire_with_stop_on_the_right_side():
    f = L.features(m1(), flow=True)
    c = f["close"].to_numpy()
    for model in ["A", "B", "C", "D", "A+C"]:
        for i, s, stop in L.model_signals(f, model):
            assert (c[i] - stop) * s > 0


def test_account_rules_limit_trades_per_day_and_day_stop():
    ts = pd.Timestamp("2025-03-03 08:00", tz="UTC")
    cands = [
        {
            "market": "BTCUSDT",
            "signal": ts + pd.Timedelta(hours=k),
            "close": ts + pd.Timedelta(hours=k, minutes=30),
            "side": "long",
            "r": -1.0,
        }
        for k in range(5)
    ]
    taken = L.simulate(cands, session=False, news=[])
    assert len(taken) == 2  # two losses hit −2 R and the per-market limit
    news = [ts + pd.Timedelta(minutes=10)]
    assert L.simulate(cands[:1], session=False, news=news) == []  # ±30 min around a release


def test_correlation_filter_keeps_only_first_same_side():
    ts = pd.Timestamp("2025-03-03 08:00", tz="UTC")
    mk = lambda m, k: {  # noqa: E731
        "market": m,
        "signal": ts + pd.Timedelta(minutes=k),
        "close": ts + pd.Timedelta(hours=2),
        "side": "long",
        "r": 1.0,
    }
    assert [t["market"] for t in L.simulate([mk("BTCUSDT", 0), mk("ETHUSDT", 15)], False, [])] == ["BTCUSDT"]


def test_model_e_book_imbalance_and_sweep():
    depth = {"bids": [["100", "3"], ["99.9", "1"], ["90", "50"]], "asks": [["100.1", "1"]]}
    assert np.isclose(S.book_imbalance(depth), (4 - 1) / 5)
    d = m1(200)[["open", "high", "low", "close"]].copy()
    d.iloc[-1, d.columns.get_loc("low")] = d["low"].iloc[-61:-1].min() * 0.99
    d.iloc[-1, d.columns.get_loc("close")] = d["low"].iloc[-61:-1].min() * 1.001
    side, stop = S.sweep(d)
    assert side == 1 and stop < d["low"].iloc[-1]


def test_model_e_run_records_paper_trade(monkeypatch, tmp_path):
    from lab import hunt as H

    d = m1(200)
    lo = d["low"].iloc[-61:-1].min()
    d.iloc[-1, d.columns.get_loc("low")] = lo * 0.99
    d.iloc[-1, d.columns.get_loc("close")] = lo * 1.001
    monkeypatch.setattr(S, "out_dir", lambda: tmp_path)
    monkeypatch.setattr(H, "fetch", lambda *a, **k: d)
    monkeypatch.setattr(S, "_get", lambda url: {"bids": [[str(lo), "9"]], "asks": [[str(lo * 1.0001), "1"]]})
    out = S.run(datetime(2024, 1, 1, 4, tzinfo=UTC))
    assert out["open"] == 2  # both markets (same fake data), paper only
    v = S.view()
    assert v["live_e"]["open"][0]["side"] == "long" and "NEPOTVRĐENO" in v["disclaimer"]


def test_api(client):
    r = client.get("/api/orderflow")
    assert r.status_code == 200 and "rules_e" in r.json()
