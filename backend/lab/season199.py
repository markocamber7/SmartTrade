"""Krug 199: month-of-year seasonality, walk-forward (no look-ahead), FX and indices (FRED daily).

PYTHONPATH=. python -m lab.season199 <scratchpad>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab import hunt138
from lab import tsmom73 as T

OUT = Path(__file__).parent / "output" / "season199.json"
COST = {"forex": 0.0001, "indeksi": 0.0002}


def monthly(s: pd.Series) -> pd.Series:
    s = s.dropna()
    s.index = pd.DatetimeIndex(s.index).tz_localize(None)
    return np.log(s).diff().groupby(s.index.to_period("M")).sum().iloc[1:]


def trades(mr: pd.Series, cost: float) -> list[tuple[pd.Period, float]]:
    out = []
    years = sorted({p.year for p in mr.index})
    for p, r in mr.items():
        hist = mr[(mr.index.month == p.month) & (mr.index.year < p.year)]
        if len(hist) < 15 or p.year == years[0]:
            continue
        t = hist.mean() / (hist.std(ddof=1) / math.sqrt(len(hist)))
        d = 1 if t >= 1.0 else -1 if t <= -1.0 else 0
        if d:
            g = d * (math.exp(r) - 1)
            out.append((p, g - cost, g, cost))
    return out


def evaluate(tr) -> dict:
    by = pd.Series([x[1] for x in tr], index=[x[0] for x in tr]).groupby(level=0).mean().sort_index()
    r = by.to_numpy()
    n = len(r)
    z = r.mean() / (r.std(ddof=1) / math.sqrt(n))
    p = 0.5 * math.erfc(z / math.sqrt(2))
    h = n // 2
    rng = np.random.default_rng(199)
    per = [x[0] for x in tr]
    g = np.array([x[2] for x in tr])
    c = np.array([x[3] for x in tr])
    ctrl = []
    for _ in range(1000):
        s_ = rng.choice([-1.0, 1.0], len(tr))
        ctrl.append(float(pd.Series(s_ * g - c, index=per).groupby(level=0).mean().mean()))
    yrs = n / 12
    return {
        "months": n,
        "trades": len(tr),
        "mean_month_pct": round(float(r.mean() * 100), 4),
        "p": round(p, 5),
        "half1_pct": round(float(r[:h].mean() * 100), 4),
        "half2_pct": round(float(r[h:].mean() * 100), 4),
        "ctrl_p95_pct": round(float(np.percentile(ctrl, 95) * 100), 4),
        "ann_pct": round(float((np.prod(1 + r) ** (1 / yrs) - 1) * 100), 2),
        "first": str(by.index[0]),
    }


def main() -> None:
    sp = Path(sys.argv[1])
    px, _ = T.load(sp / "fred73")
    fx = {c: px[c].loc[:"2026-11-30"] for c in ("EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "NOK")}
    ix = hunt138.data(sp, "indeksi")
    ind = {k: ix[k]["close"].loc[:"2026-11-30"] for k in ("NDX", "SPX", "DJIA")}
    res = {}
    for cls, syms in (("forex", fx), ("indeksi", ind)):
        tr = [x for s in syms.values() for x in trades(monthly(s), COST[cls])]
        ev = evaluate(tr)
        ev["prolaz"] = bool(
            ev["mean_month_pct"] > 0
            and ev["p"] < 0.025
            and ev["half1_pct"] > 0
            and ev["half2_pct"] > 0
            and ev["mean_month_pct"] > ev["ctrl_p95_pct"]
        )
        res[cls] = ev
        print(cls, json.dumps(ev), flush=True)
    OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
