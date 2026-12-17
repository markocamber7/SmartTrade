"""Krug 166: RSI(2) (krug 81, identično) na 8 NASDAQ indeksa država, BH nad 8 p.

PYTHONPATH=. python -m lab.rsi166 <scratchpad>  → lab/output/rsi166.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg, p_value_positive_mean
from lab.rsi81 import POST, evaluate, read, trades

O = Path(__file__).parent / "output"
CC = ["AU", "CA", "CH", "DE", "FR", "GB", "HK", "KR"]
END = pd.Timestamp("2026-12-01")


def main(scratch: str) -> None:
    sp = Path(scratch) / "fred100"
    rng = np.random.default_rng(166)
    res, allt = [], []
    for c in CC:
        s = read(sp, f"NASDAQNQ{c}LC")
        s = s[s.index < END]
        e = evaluate(c, s, POST, 40, False, rng)
        st = e["stats_net_pct"]
        res.append(e)
        t = trades(s[s.index >= pd.Timestamp(POST) - pd.Timedelta(days=420)], 10, False)
        allt.append(t[t.t_sig >= POST])
        print(
            c,
            st["n"],
            round(st["mean_r"], 3),
            "p",
            round(st["p"], 4),
            "win",
            round(st["win"], 2),
            "kriteriji",
            e["passes_criteria"],
        )
    mask = benjamini_hochberg(np.array([e["stats_net_pct"]["p"] for e in res]), 0.05)[0]
    for e, m in zip(res, mask, strict=True):
        # kriteriji kruga 81 osim praga p (ALPHA) — ponovno provjereno bez njega, zatim BH
        e["bh"] = bool(m)
    t = pd.concat(allt)
    m = t.groupby(t.t_sig.dt.to_period("M")).net.sum()
    months = pd.period_range("2009-01", "2026-11", freq="M")
    m = m.reindex(months, fill_value=0.0).to_numpy()
    pooled = {"n": len(t), "mean_pct": float(t.net.mean() * 100), "p_month_sum": float(p_value_positive_mean(m))}
    print("skupno", pooled)
    (O / "rsi166.json").write_text(json.dumps({"indeksi": res, "skupno": pooled}, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
