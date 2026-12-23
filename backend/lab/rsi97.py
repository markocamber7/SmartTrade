"""Round 97: round-81 RSI(2) rule on Binance BTCUSDT/ETHUSDT daily (pre-registered). PYTHONPATH=. python -m lab.rsi97"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import control, trades

OUT = Path(__file__).resolve().parent / "output" / "rsi97"
D = Path(__file__).resolve().parent / "output" / "survivor51" / "d"
K = {"cost": 0.0018, "swap": 0.0}


def run() -> dict:
    rng = np.random.default_rng(97)
    alls, allc, lag, sym = [], [], [], {}
    plat: dict[int, list] = {t: [] for t in (5, 10, 15, 20, 25)}
    for s in ("BTCUSDT", "ETHUSDT"):
        c = pd.read_pickle(D / f"{s}.pkl")["close"]
        c.index = c.index.tz_localize(None)
        tr = trades(c, 10, False, **K)
        alls.append(tr.assign(sym=s))
        sym[s] = float(tr.net.mean())
        allc.append(control(c, tr, False, rng, 0.0018, 0.0) * len(tr))
        lag.append(trades(c, 10, False, lag=1, **K))
        for t in plat:
            plat[t].append(trades(c, t, False, **K))
    tr = pd.concat(alls).sort_values("t_in").reset_index(drop=True)
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    ctrl = sum(allc) / len(tr)
    p95 = float(np.percentile(ctrl, 95))
    lg = float(pd.concat(lag).net.mean())
    pl = {t: float(pd.concat(v).net.mean()) for t, v in plat.items()}
    halves = [float(tr.net.iloc[:h].mean()), float(tr.net.iloc[h:].mean())]
    ok = bool(
        st["n"] >= 60
        and st["mean_r"] > 0
        and st["p"] < 0.0125
        and min(halves) > 0
        and min(sym.values()) > 0
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] > p95
        and lg > 0
        and sum(v > 0 for v in pl.values()) >= 4
    )
    res = {
        "round": 97,
        **st,
        "halves": halves,
        "by_symbol": sym,
        "control_mean": float(ctrl.mean()),
        "control_p95": p95,
        "lag1": lg,
        "plateau": pl,
        "passed": ok,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), default=str))
