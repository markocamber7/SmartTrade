"""Krug 201: month-end FX hedge-rebalancing flow (Melvin & Prins 2015), FRED daily.

PYTHONPATH=. python -m lab.hedge201 <scratchpad>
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

OUT = Path(__file__).parent / "output" / "hedge201.json"
COST = 0.0001
MAP = {"EUR": ("DE", "FR"), "GBP": ("GB",), "CHF": ("CH",), "CAD": ("CA",), "AUD": ("AU",), "JPY": ("NIKKEI",)}


def naive(s: pd.Series) -> pd.Series:
    s = s.dropna().astype(float)
    s.index = pd.DatetimeIndex(s.index).tz_localize(None).normalize()
    return s[~s.index.duplicated()]


def ret(s: pd.Series, m0: pd.Timestamp, s_day: pd.Timestamp) -> float:
    a, b = s.loc[:m0], s.loc[:s_day]
    return float(b.iloc[-1] / a.iloc[-1] - 1) if len(a) and len(b) else np.nan


def main() -> None:
    sp = Path(sys.argv[1])
    px, _ = T.load(sp / "fred73")
    ix = hunt138.data(sp, "indeksi")
    us = naive(px["NASDAQ"])
    eq = {k: naive(v["close"]) for k, v in ix.items()}
    rows = []
    for cur, locs in MAP.items():
        fx = naive(px[cur]).loc["2001-04-01":"2026-11-30"]
        for _, g in fx.groupby(fx.index.to_period("M")):
            if len(g) < 10:
                continue
            t_last, s_day, t_in = g.index[-1], g.index[-4], g.index[-3]
            m0 = g.index[0] - pd.Timedelta(days=1)

            loc_r = np.nanmean([ret(eq[x], m0, s_day) for x in locs])
            rel = ret(us, m0, s_day) - loc_r
            if not np.isfinite(rel) or rel == 0:
                continue
            d = 1 if rel > 0 else -1
            nxt = fx.loc[t_last:].iloc[1:2]
            r = d * (g.loc[t_last] / g.loc[t_in] - 1) - COST
            r1 = d * (nxt.iloc[0] / g.loc[t_in] - 1) - COST if len(nxt) else np.nan
            rows.append({"cur": cur, "month": str(g.index[-1].to_period("M")), "r": r, "r_t1": r1})
    df = pd.DataFrame(rows)
    mm = df.groupby("month").r.mean()
    r = mm.to_numpy()
    n = len(r)

    def p1(x: np.ndarray) -> float:
        z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
        return 0.5 * math.erfc(z / math.sqrt(2))

    post = mm[mm.index >= "2015-07"].to_numpy()
    res = {
        "months": n,
        "mean_month_pct": round(float(r.mean() * 100), 4),
        "p": round(p1(r), 5),
        "half1_pct": round(float(r[: n // 2].mean() * 100), 4),
        "half2_pct": round(float(r[n // 2 :].mean() * 100), 4),
        "post2015_pct": round(float(post.mean() * 100), 4),
        "post2015_p": round(p1(post), 4),
        "hit": round(float((r > 0).mean()), 3),
        "ann_pct_unlevered": round(float(((1 + mm).prod() ** (12 / n) - 1) * 100), 2),
        "by_cur": {c: round(float(g.r.mean() * 100), 4) for c, g in df.groupby("cur")},
        "exit_t1_pct": round(float(df.groupby("month").r_t1.mean().mean() * 100), 4),
    }
    res["prolaz"] = bool(
        res["mean_month_pct"] > 0
        and res["p"] < 0.05
        and res["half1_pct"] > 0
        and res["half2_pct"] > 0
        and res["post2015_pct"] > 0
    )
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps(res))


if __name__ == "__main__":
    main()
