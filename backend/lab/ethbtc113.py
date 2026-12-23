"""Round 113: ETH/BTC ratio z-score mean reversion (pre-registered).

PYTHONPATH=. python -m lab.ethbtc113
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ethbtc113"
DATA = Path(__file__).resolve().parent / "output" / "survivor51" / "d"
COST = 0.0036
MAX_DAYS = 20


def series() -> pd.Series:
    e = pd.read_pickle(DATA / "ETHUSDT.pkl")["close"]
    b = pd.read_pickle(DATA / "BTCUSDT.pkl")["close"]
    return np.log(e / b).dropna()


def trades(x: pd.Series, lag: int = 0) -> pd.DataFrame:
    z = ((x - x.rolling(20).mean()) / x.rolling(20).std()).to_numpy()
    v, t = x.to_numpy(), x.index
    out, i = [], 20
    while i < len(v) - lag - 1:
        if abs(z[i]) <= 2 or np.isnan(z[i]):
            i += 1
            continue
        side = 1.0 if z[i] < -2 else -1.0
        e = i + lag
        j = e + 1
        while j < len(v) - 1 and j - e < MAX_DAYS and not (side * z[j] >= 0):
            j += 1
        g = side * (v[j] - v[e])
        out.append({"t": t[i], "days": j - e, "side": side, "gross": g, "net": g - COST})
        i = j + 1
    return pd.DataFrame(out)


def run() -> dict[str, Any]:
    x = series().loc["2017-12-01":"2026-11-30"]
    tr = trades(x)
    tr = tr[tr.t >= "2018-01-01"].reset_index(drop=True)
    lag = trades(x, 1)
    lag = lag[lag.t >= "2018-01-01"]
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    rng = np.random.default_rng(113)
    v = x.loc["2018-01-01":].to_numpy()
    hold = tr.days.to_numpy()
    ctrl = np.empty(1000)
    for k in range(1000):
        e = rng.integers(0, len(v) - MAX_DAYS - 1, size=len(hold))
        s = rng.choice([-1.0, 1.0], size=len(hold))
        ctrl[k] = float(np.mean(s * (v[e + hold] - v[e]) - COST))
    yrs = tr.groupby(tr.t.dt.year).net.mean()
    res = {
        "round": 113,
        **st,
        "gross": float(tr.gross.mean()),
        "halves": [float(tr.net.iloc[:h].mean()), float(tr.net.iloc[h:].mean())],
        "years": {int(y): round(float(m) * 100, 2) for y, m in yrs.items()},
        "control_mean": float(ctrl.mean()),
        "control_p95": float(np.percentile(ctrl, 95)),
        "lag1": float(lag.net.mean()),
        "avg_days": float(tr.days.mean()),
        "long_eth_mean": float(tr.net[tr.side > 0].mean()),
        "short_eth_mean": float(tr.net[tr.side < 0].mean()),
    }
    res["passed"] = bool(
        st["n"] >= 40
        and st["mean_r"] > 0
        and st["p"] < 0.05
        and min(res["halves"]) > 0
        and (yrs > 0).sum() >= 5
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] > res["control_p95"]
        and res["lag1"] > 0
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
