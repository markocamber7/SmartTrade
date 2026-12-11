"""Round 102: Connors "VIX stretch" on DJIA+VXD, WTI+OVX, EURUSD+EVZ (pre-registered).

PYTHONPATH=. python -m lab.vstretch102 <fred102_dir> <fred73_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import control, read, rsi2

OUT = Path(__file__).resolve().parent / "output" / "vstretch102"
LO = "2009-01-01"


def trades(c: pd.Series, v: pd.Series, cost: float, swap: float, lag: int = 0) -> pd.DataFrame:
    c = c.dropna()
    v = v.reindex(c.index).ffill(limit=2)
    px, t = c.to_numpy(), c.index
    s200 = c.rolling(200).mean().to_numpy()
    r = rsi2(c).to_numpy()
    three = ((v / v.rolling(10).mean() - 1 >= 0.05).astype(float).rolling(3).sum() == 3).to_numpy()
    out, i, n = [], 200, len(px)
    while i < n - lag - 1:
        if not (px[i] > s200[i] and three[i]):
            i += 1
            continue
        e = i + lag
        j = e + 1
        while j < n and not r[j] > 65:
            j += 1
        if j >= n:
            break
        g = px[j] / px[e] - 1
        nights = (t[j] - t[e]).days
        out.append(
            {
                "t_sig": t[i],
                "t_in": t[e],
                "t_out": t[j],
                "side": 1,
                "days": j - e,
                "gross": g,
                "net": g - cost - swap * nights,
            }
        )
        i = j + 1
    return pd.DataFrame(out)


def run(d102: Path, d73: Path) -> dict[str, Any]:
    rng = np.random.default_rng(102)
    wti = read(d73, "DCOILWTICO")
    mk = {
        "DJIA+VXD": (read(d102, "DJIA"), read(d102, "VXDCLS"), 0.0003, 0.0002),
        "WTI+OVX": (wti[wti > 0], read(d102, "OVXCLS"), 0.0005, 0.0002),
        "EURUSD+EVZ": (read(d73, "DEXUSEU"), read(d102, "EVZCLS"), 0.0002, 0.0001),
    }
    alls, ctrl, lag, per = [], np.zeros(1000), [], {}
    for name, (c, v, cost, swap) in mk.items():
        tr = trades(c, v, cost, swap)
        tr = tr[tr.t_sig >= LO] if len(tr) else tr
        per[name] = {"n": len(tr), "mean_pct": float(tr.net.mean() * 100) if len(tr) else None}
        if len(tr):
            alls.append(tr.assign(m=name))
            ctrl += control(c, tr, False, rng, cost, swap) * len(tr)
        lg = trades(c, v, cost, swap, lag=1)
        lag.append(lg[lg.t_sig >= LO] if len(lg) else lg)
    tr = pd.concat(alls).sort_values("t_in").reset_index(drop=True)
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    halves = [float(tr.net.iloc[:h].mean() * 100), float(tr.net.iloc[h:].mean() * 100)]
    ctrl /= len(tr)
    p95 = float(np.percentile(ctrl, 95) * 100)
    lagm = float(pd.concat(lag).net.mean() * 100)
    npos = sum(v["mean_pct"] is not None and v["mean_pct"] > 0 for v in per.values())
    ok = bool(
        st["n"] >= 60
        and st["mean_r"] > 0
        and st["p"] < 0.05
        and npos >= 2
        and min(halves) > 0
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] * 100 > p95
        and lagm > 0
    )
    res = {
        "round": 102,
        "n": st["n"],
        "mean_net_pct": st["mean_r"] * 100,
        "p": st["p"],
        "win": st["win"],
        "pf": st["pf"],
        "wo_top5_pct": (st["without_top5"] or 0) * 100,
        "gross_pct": float(tr.gross.mean() * 100),
        "halves_pct": halves,
        "by_market": per,
        "control_mean_pct": float(ctrl.mean() * 100),
        "control_p95_pct": p95,
        "lag1_pct": lagm,
        "passed": ok,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1]), Path(sys.argv[2])), indent=1, default=str))
