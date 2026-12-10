from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.services import supertrend_1h as S
from lab import aibots116 as L


def _df(n: int = 1500, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    o = np.concatenate([[c[0]], c[:-1]])
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.005, n))
    lo = np.minimum(o, c) * (1 - rng.uniform(0, 0.005, n))
    idx = pd.date_range("2026-01-01", periods=n, freq="1h")
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": 1.0}, index=idx)


def test_matches_lab_rule():
    df = _df()
    st_a, d_a = S.supertrend(df)
    st_b, d_b = L.supertrend(df)
    assert np.array_equal(d_a, d_b)
    assert np.allclose(st_a, st_b, equal_nan=True)
    lab = L.grok(df)
    app = pd.DataFrame(S.track(df, forward_start="2000-01-01")["closed"])
    lab = lab[lab.t >= df.index[S.PERIOD + 1]]  # lab loop starts at bar 211; compare the common part
    app = app[pd.to_datetime(app.entry_time) >= lab.t.iloc[0]].head(len(lab))
    assert len(app) == len(lab)
    assert np.allclose(app.net_pct.to_numpy(), lab.net.to_numpy() * 100)


def test_forward_start_filters_and_open():
    df = _df()
    out = S.track(df, forward_start=str(df.index[-1] + pd.Timedelta(hours=1)))
    assert out["status"] == "ok" and out["closed"] == [] and out["open"] is None
    assert S.track(df.iloc[:50])["status"] == "nema podataka"


def test_fetch_drops_forming_candle():
    t0 = int(pd.Timestamp("2026-12-11T00:00", tz="UTC").timestamp() * 1000)
    k = [[t0 + i * 3_600_000, "1", "2", "0.5", "1.5", "10"] for i in range(5)]
    df = S.fetch("BTCUSDT", now=datetime(2026, 12, 11, 4, 30, tzinfo=UTC), get=lambda url, params: k)
    assert len(df) == 4 and df.index[-1] == pd.Timestamp("2026-12-11T03:00")


def test_messages_and_summary():
    data = {
        "markets": [
            {
                "status": "ok",
                "symbol": "BTC",
                "time": "2026-12-11 05:00:00",
                "price": 100.0,
                "ema200": 90.0,
                "supertrend": 95.0,
                "open": {"side": 1, "entry_time": "2026-12-11 05:00:00", "entry": 100.0},
                "closed": [{"side": -1, "entry_time": "a", "entry": 1, "exit_time": "b", "exit": 1, "net_pct": -0.2}],
            }
        ]
    }
    keys = [m[0] for m in S.messages(data)]
    assert keys == ["st1h:in:BTC:2026-12-11 05:00:00", "st1h:close:BTC:a"]
    s = S.summary(data["markets"])
    assert s["n"] == 1 and s["state"] == "premalo"
    assert S.summary([{"closed": [{"net_pct": -1.0}] * 100 + [{"net_pct": -0.5}]}])["state"] == "pad"
