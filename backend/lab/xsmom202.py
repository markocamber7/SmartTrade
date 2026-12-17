"""Krug 202: cross-sectional currency momentum (G10 vs USD), monthly, FRED H.10.

PYTHONPATH=. python -m lab.xsmom202 <scratchpad>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab import tsmom73 as T

OUT = Path(__file__).parent / "output" / "xsmom202.json"
CUR = ["EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "SEK", "NOK"]
COST = 0.0002


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def main() -> None:
    px, _ = T.load(Path(sys.argv[1]) / "fred73")
    m = pd.DataFrame({c: px[c] for c in CUR})
    m.index = pd.DatetimeIndex(m.index).tz_localize(None)
    m = m.loc[:"2026-11-30"].resample("ME").last()
    ret = m.pct_change()
    res = {}
    for f in (1, 3, 12):
        form = m.pct_change(f)
        w_prev = pd.Series(0.0, index=CUR)
        out = []
        for t in range(f + 1, len(m) - 1):
            sc = form.iloc[t].dropna()
            if len(sc) < 7:
                continue
            o = sc.sort_values()
            w = pd.Series(0.0, index=CUR)
            w[o.index[-3:]] = 1 / 3
            w[o.index[:3]] = -1 / 3
            nxt = ret.iloc[t + 1].reindex(CUR).fillna(0.0)
            turn = (w - w_prev).abs().sum()
            out.append((m.index[t + 1], float((w * nxt).sum() - COST * turn)))
            w_prev = w
        s = pd.Series([x for _, x in out], index=[t for t, _ in out])
        r = s.to_numpy()
        n = len(r)
        eq = (1 + s).cumprod()
        post = s[s.index >= "2012-07-01"].to_numpy()
        row = {
            "months": n,
            "first": str(s.index[0].date()),
            "mean_month_pct": round(float(r.mean() * 100), 4),
            "p": round(p1(r), 5),
            "half1_pct": round(float(r[: n // 2].mean() * 100), 4),
            "half2_pct": round(float(r[n // 2 :].mean() * 100), 4),
            "post2012_pct": round(float(post.mean() * 100), 4),
            "ann_pct": round(float((eq.iloc[-1] ** (12 / n) - 1) * 100), 2),
            "sharpe": round(float(r.mean() / r.std(ddof=1) * math.sqrt(12)), 2),
            "max_dd_pct": round(float((eq / eq.cummax() - 1).min() * 100), 1),
        }
        row["prolaz"] = bool(
            row["mean_month_pct"] > 0
            and row["p"] < 0.05 / 3
            and row["half1_pct"] > 0
            and row["half2_pct"] > 0
            and row["post2012_pct"] > 0
        )
        res[f"F{f}"] = row
        print(f, json.dumps(row), flush=True)
    OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
