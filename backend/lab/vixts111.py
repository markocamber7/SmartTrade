"""Round 111: VIX/VIX3M inversion -> long index for 20 trading days (pre-registered).

PYTHONPATH=. python -m lab.vixts111 <scratchpad_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import IDX_COST, IDX_SWAP, read

OUT = Path(__file__).resolve().parent / "output" / "vixts111"
HOLD = 20


def trades(px: pd.Series, ratio: pd.Series, thr: float, lag: int = 0) -> pd.DataFrame:
    df = pd.concat({"px": px, "r": ratio}, axis=1, sort=True).dropna()
    p, r, t = df["px"].to_numpy(), df["r"].to_numpy(), df.index
    out, i = [], 1
    while i < len(p) - HOLD - lag:
        if r[i] >= thr and r[i - 1] < thr:
            e = i + lag
            x = e + HOLD
            nights = (t[x] - t[e]).days
            g = p[x] / p[e] - 1
            out.append({"t": t[i], "i": e, "gross": g, "net": g - IDX_COST - nights * IDX_SWAP})
            i = x + 1
        else:
            i += 1
    return pd.DataFrame(out)


def control(px: pd.Series, n: int, rng: np.random.Generator) -> np.ndarray:
    p, t = px.to_numpy(), px.index
    res = np.empty(1000)
    for k in range(1000):
        e = rng.integers(0, len(p) - HOLD, size=n)
        nights = np.array([(t[i + HOLD] - t[i]).days for i in e])
        res[k] = float(np.mean(p[e + HOLD] / p[e] - 1 - IDX_COST - nights * IDX_SWAP))
    return res


def run(scratch: Path) -> dict[str, Any]:
    vix = read(scratch / "fred81", "VIXCLS")
    vix3m = read(scratch / "fred111", "VXVCLS")
    ratio = (vix / vix3m).dropna()
    ndx = read(scratch / "fred81", "NASDAQ100").loc["2008-01-01":"2026-11-30"]
    rng = np.random.default_rng(111)
    tr = trades(ndx, ratio, 1.0)
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    ctrl = control(ndx, len(tr), rng)
    lag = trades(ndx, ratio, 1.0, lag=1)
    plateau = {str(t): float(trades(ndx, ratio, t).net.mean()) for t in (0.95, 1.0, 1.05, 1.1)}
    rep = {}
    for sid, d in (("SP500", "fred81"), ("DJIA", "fred102")):
        px = read(scratch / d, sid).loc["2016-12-01":"2026-11-30"]
        rtr = trades(px, ratio, 1.0)
        rep[sid] = {"n": len(rtr), "mean": float(rtr.net.mean())}
    top3 = np.sort(tr.net.to_numpy())[:-3]
    res = {
        "round": 111,
        **st,
        "gross": float(tr.gross.mean()),
        "halves": [float(tr.net.iloc[:h].mean()), float(tr.net.iloc[h:].mean())],
        "without_top3": float(top3.mean()),
        "control_mean": float(ctrl.mean()),
        "control_p95": float(np.percentile(ctrl, 95)),
        "lag1": float(lag.net.mean()),
        "plateau": plateau,
        "replication": rep,
        "years": {int(y): round(float(v) * 100, 2) for y, v in tr.groupby(tr.t.dt.year).net.mean().items()},
        "dates": [str(d.date()) for d in tr.t],
    }
    res["passed"] = bool(
        st["n"] >= 30
        and st["mean_r"] > 0
        and st["p"] < 0.05
        and min(res["halves"]) > 0
        and res["without_top3"] > 0
        and st["mean_r"] > res["control_p95"]
        and res["lag1"] > 0
        and sum(v > 0 for v in plateau.values()) >= 3
        and all(v["mean"] > 0 for v in rep.values())
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]))
    r.pop("dates")
    print(json.dumps(r, indent=1, default=str))
