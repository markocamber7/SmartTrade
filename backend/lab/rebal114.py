"""Round 114: month-end FX hedge-rebalancing flows (Melvin and Prins 2015), pre-registered.

PYTHONPATH=. python -m lab.rebal114 <scratchpad_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import read

OUT = Path(__file__).resolve().parent / "output" / "rebal114"
# currency: (FRED id, inverted?, foreign index ids, data dir of index)
PAIRS = {
    "EUR": ("DEXUSEU", False, ["NASDAQNQDELC", "NASDAQNQFRLC"], "fred100"),
    "GBP": ("DEXUSUK", False, ["NASDAQNQGBLC"], "fred100"),
    "JPY": ("DEXJPUS", True, ["NIKKEI225"], "fred92"),
    "CHF": ("DEXSZUS", True, ["NASDAQNQCHLC"], "fred100"),
    "CAD": ("DEXCAUS", True, ["NASDAQNQCALC"], "fred100"),
    "AUD": ("DEXUSAL", False, ["NASDAQNQAULC"], "fred100"),
    "KRW": ("DEXKOUS", True, ["NASDAQNQKRLC"], "fred100"),
}
POST = pd.Timestamp("2015-07-01")


def ret_between(s: pd.Series, a: pd.Timestamp, b: pd.Timestamp) -> float:
    x0 = s.loc[:a]
    x1 = s.loc[:b]
    if not len(x0) or not len(x1):
        return np.nan
    return float(x1.iloc[-1] / x0.iloc[-1] - 1)


def trades(scratch: Path, cur: str) -> pd.DataFrame:
    sid, inv, idx, d = PAIRS[cur]
    fx = read(scratch / ("fred114" if sid == "DEXKOUS" else "fred73"), sid)
    fx = 1 / fx if inv else fx
    us = read(scratch / "fred81", "NASDAQ100")
    fo = [read(scratch / d, i) for i in idx]
    cost = 0.0005 if cur == "KRW" else 0.0002
    out = []
    months = fx.groupby(fx.index.to_period("M"))
    prev_end = None
    for _, g in months:
        if prev_end is None or len(g) < 6:
            prev_end = g.index[-1]
            continue
        d_sig, d_in, d_out = g.index[-4], g.index[-3], g.index[-1]
        r_us = ret_between(us, prev_end, d_sig)
        r_fo = np.nanmean([ret_between(s, prev_end, d_sig) for s in fo])
        prev_end = g.index[-1]
        if np.isnan(r_us) or np.isnan(r_fo) or d_sig < pd.Timestamp("2002-01-01"):
            continue
        side = 1.0 if r_us > r_fo else -1.0
        g_ret = side * (fx.loc[d_out] / fx.loc[d_in] - 1)
        out.append(
            {
                "t": d_out,
                "cur": cur,
                "side": side,
                "ex": fx.loc[d_out] / fx.loc[d_in] - 1,
                "net": g_ret - cost,
                "cost": cost,
            }
        )
    return pd.DataFrame(out)


def run(scratch: Path) -> dict[str, Any]:
    allt = pd.concat([trades(scratch, c) for c in PAIRS]).sort_values("t").reset_index(drop=True)
    post = allt[allt.t >= POST].reset_index(drop=True)
    pre = allt[allt.t < POST]
    st = stats(post.net.to_numpy())
    h = len(post) // 2
    rng = np.random.default_rng(114)
    ex, cost = post.ex.to_numpy(), post.cost.to_numpy()
    ctrl = np.array([np.mean(rng.choice([-1.0, 1.0], len(ex)) * ex - cost) for _ in range(1000)])
    yrs = post.groupby(post.t.dt.year).net.mean()
    per = post.groupby("cur").net.mean()
    res = {
        "round": 114,
        **st,
        "halves": [float(post.net.iloc[:h].mean()), float(post.net.iloc[h:].mean())],
        "per_currency_pct": {k: round(float(v) * 100, 4) for k, v in per.items()},
        "years_pos": float((yrs > 0).mean()),
        "years_pct": {int(k): round(float(v) * 100, 4) for k, v in yrs.items()},
        "control_mean": float(ctrl.mean()),
        "control_p95": float(np.percentile(ctrl, 95)),
        "pre_mean": float(pre.net.mean()),
        "pre_n": len(pre),
        "pre_p": stats(pre.net.to_numpy())["p"],
    }
    res["passed"] = bool(
        st["mean_r"] > 0
        and st["p"] < 0.05
        and min(res["halves"]) > 0
        and int((per > 0).sum()) >= 5
        and (st["without_top5"] or -1) > 0
        and res["years_pos"] >= 0.6
        and st["mean_r"] > res["control_p95"]
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1, default=str))
