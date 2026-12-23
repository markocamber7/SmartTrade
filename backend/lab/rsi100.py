"""Round 100: round-81 RSI(2) rule on 8 non-US equity markets (FRED Nasdaq country indices, local currency).

PYTHONPATH=. python -m lab.rsi100 <fred100_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import control, read, trades

OUT = Path(__file__).resolve().parent / "output" / "rsi100"
MARKETS = {"DE": "GER", "GB": "UK", "FR": "FRA", "HK": "HK", "AU": "AUS", "CA": "CAN", "CH": "SUI", "KR": "KOR"}
LO = "2009-01-01"


def run(d: Path) -> dict[str, Any]:
    rng = np.random.default_rng(100)
    alls, ctrl_sum, lag, per = [], np.zeros(1000), [], {}
    plat: dict[int, list] = {t: [] for t in (5, 10, 15, 20, 25)}
    for code, name in MARKETS.items():
        c = read(d, f"NASDAQNQ{code}LC")
        c = c[c.index >= pd.Timestamp(LO) - pd.Timedelta(days=420)]
        tr = trades(c, 10, False)
        tr = tr[tr.t_sig >= LO]
        per[name] = {"n": len(tr), "mean_pct": float(tr.net.mean() * 100) if len(tr) else None}
        alls.append(tr.assign(m=name))
        if len(tr):
            ctrl_sum += control(c, tr, False, rng) * len(tr)
        lg = trades(c, 10, False, lag=1)
        lag.append(lg[lg.t_sig >= LO])
        for t in plat:
            x = trades(c, t, False)
            plat[t].append(x[x.t_sig >= LO])
    tr = pd.concat(alls).sort_values("t_in").reset_index(drop=True)
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    halves = [float(tr.net.iloc[:h].mean() * 100), float(tr.net.iloc[h:].mean() * 100)]
    ctrl = ctrl_sum / len(tr)
    p95 = float(np.percentile(ctrl, 95) * 100)
    lagm = float(pd.concat(lag).net.mean() * 100)
    pl = {t: float(pd.concat(v).net.mean() * 100) for t, v in plat.items()}
    npos = sum(v["mean_pct"] is not None and v["mean_pct"] > 0 for v in per.values())
    ok = bool(
        st["n"] >= 300
        and st["mean_r"] > 0
        and st["p"] < 0.01
        and npos >= 6
        and min(halves) > 0
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] * 100 > p95
        and lagm > 0
        and sum(v > 0 for v in pl.values()) >= 4
    )
    res = {
        "round": 100,
        "n": st["n"],
        "mean_net_pct": st["mean_r"] * 100,
        "p": st["p"],
        "win": st["win"],
        "pf": st["pf"],
        "wo_top5_pct": (st["without_top5"] or 0) * 100,
        "gross_mean_pct": float(tr.gross.mean() * 100),
        "halves_pct": halves,
        "markets_positive": npos,
        "by_market": per,
        "control_mean_pct": float(ctrl.mean() * 100),
        "control_p95_pct": p95,
        "lag1_mean_pct": lagm,
        "plateau_pct": pl,
        "by_year": {
            int(y): [int(g.count()), round(float(g.mean()) * 100, 3)] for y, g in tr.groupby(tr.t_sig.dt.year).net
        },
        "passed": ok,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1, default=str))
