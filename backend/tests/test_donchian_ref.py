"""Round 45: reproduced Donchian trend rules (channel, regime, limit fill, stop before trail, R), service, API."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.services import donchian_ref as S
from lab import donchian_ref as D


def frame(close: np.ndarray, start: str = "2024-01-01") -> pd.DataFrame:
    idx = pd.date_range(start, periods=len(close), freq="4h", tz="UTC")
    o = np.r_[close[0], close[:-1]]
    return pd.DataFrame(
        {"open": o, "high": np.maximum(o, close) + 0.5, "low": np.minimum(o, close) - 0.5, "close": close}, index=idx
    )


def test_channel_excludes_the_current_bar():
    df = frame(np.arange(1.0, 40.0))
    ind = D.indicators(df, D.Cfg(entry_period=5, regime=0))
    assert np.isnan(ind["up"][4]) and ind["up"][5] == df["high"].iloc[:5].max()
    assert ind["up"][10] == df["high"].iloc[5:10].max()


def test_breakout_long_fills_trails_and_stops():
    up = np.r_[np.full(120, 100.0) + np.sin(np.arange(120)) * 0.2, np.linspace(101, 130, 30), np.linspace(129, 110, 20)]
    df = frame(up)
    st: dict = {}
    tr = D.backtest(df, D.Cfg(), D.Fees(), state=st)
    assert tr and tr[0]["side"] == "long"
    assert pd.Timestamp(tr[0]["open"]) > pd.Timestamp(tr[0]["signal"])  # entry after the signal bar
    assert tr[0]["exit"] > tr[0]["entry"] and tr[0]["r"] > 0  # the trail locked in profit
    assert {"position", "pending", "last"} <= set(st)


def test_regime_filter_blocks_longs_below_sma():
    down = np.r_[np.linspace(200, 100, 150), np.full(30, 100.0), [104.0]]
    df = frame(down)
    sig = D.signal_at(D.indicators(df, D.Cfg()), df["close"].to_numpy(), len(df) - 1, D.Cfg())
    assert sig is None
    sig0 = D.signal_at(D.indicators(df, D.Cfg(regime=0)), df["close"].to_numpy(), len(df) - 1, D.Cfg(regime=0))
    assert sig0 and sig0[0] == 1


def test_metrics_and_portfolio_shapes():
    rng = np.random.default_rng(1)
    days = pd.date_range("2022-01-01", periods=300, freq="D", tz="UTC")
    trades = [
        {"open": str(d), "close": str(d + pd.Timedelta(days=2)), "signal": str(d), "r": float(x), "side": "long"}
        for d, x in zip(days, rng.normal(0.1, 1.5, 300), strict=True)
    ]
    m = D.metrics(trades)
    assert m["n"] == 300 and -1 < m["max_dd"] <= 0 and "2022" in m["years"]
    p = D.portfolio(trades, max_open=1)
    assert p["trades_taken"] <= 300 and p["max_dd"] <= 0


def test_service_run_view_and_messages(monkeypatch, tmp_path):
    monkeypatch.setattr(S, "out_dir", lambda: tmp_path)
    up = np.r_[np.full(160, 100.0) + np.sin(np.arange(160)) * 0.2, np.linspace(101, 120, 12)]
    monkeypatch.setattr(S, "_bars", lambda sym, now: frame(up, "2026-11-01") if sym == "BTC" else None)
    data = S.run(datetime(2026, 11, 29, tzinfo=UTC))
    btc = next(m for m in data["markets"] if m["market"] == "BTC")
    assert btc["status"] == "ok" and (btc["position"] or btc["pending"])
    assert next(m for m in data["markets"] if m["market"] == "ETH")["status"] == "nema podataka"
    v = S.view()
    assert v["live"]["markets"] and "NEPOTVRĐENO" in v["disclaimer"]
    pos = btc["position"] or btc["pending"]
    assert S.size(pos["entry"], pos["stop"])["risk_usd"] == 50.0


def test_api(client):
    r = client.get("/api/donchian")
    assert r.status_code == 200 and "rules" in r.json()
