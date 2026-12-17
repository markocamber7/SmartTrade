"""Round 101: Connors "VIX stretch" on BTC/ETH with Deribit DVOL (pre-registered).

PYTHONPATH=. python -m lab.dvol101 <dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import control, rsi2

OUT = Path(__file__).resolve().parent / "output" / "dvol101"
D51 = Path(__file__).resolve().parent / "output" / "survivor51" / "d"
COST = 0.0018


def trades(c: pd.Series, v: pd.Series, lag: int = 0) -> pd.DataFrame:
    v = v.reindex(c.index)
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
        out.append({"t_sig": t[i], "t_in": t[e], "t_out": t[j], "side": 1, "days": j - e, "gross": g, "net": g - COST})
        i = j + 1
    return pd.DataFrame(out)


def run(d: Path) -> dict[str, Any]:
    rng = np.random.default_rng(101)
    alls, ctrl, lag, sym = [], np.zeros(1000), [], {}
    for cur in ("BTC", "ETH"):
        c = pd.read_pickle(D51 / f"{cur}USDT.pkl")["close"]
        c.index = c.index.tz_localize(None)
        raw = json.loads((d / f"{cur}_all.json").read_text())
        v = pd.Series([x[4] for x in raw], index=pd.to_datetime([x[0] for x in raw], unit="ms")).sort_index()
        tr = trades(c, v)
        sym[cur] = {"n": len(tr), "mean": float(tr.net.mean()) if len(tr) else None}
        if len(tr):
            alls.append(tr.assign(sym=cur))
            ctrl += control(c, tr, False, rng, COST, 0.0) * len(tr)
        lag.append(trades(c, v, lag=1))
    tr = pd.concat(alls).sort_values("t_in").reset_index(drop=True)
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    halves = [float(tr.net.iloc[:h].mean()), float(tr.net.iloc[h:].mean())]
    ctrl /= len(tr)
    p95 = float(np.percentile(ctrl, 95))
    lagm = float(pd.concat(lag).net.mean())
    wo3 = float(np.sort(tr.net.to_numpy())[:-3].mean())
    ok = bool(
        st["n"] >= 25
        and st["mean_r"] > 0
        and st["p"] < 0.05
        and all(x["mean"] is not None and x["mean"] > 0 for x in sym.values())
        and min(halves) > 0
        and wo3 > 0
        and st["mean_r"] > p95
        and lagm > 0
    )
    res = {
        "round": 101,
        **st,
        "gross": float(tr.gross.mean()),
        "halves": halves,
        "by_symbol": sym,
        "wo_top3": wo3,
        "control_mean": float(ctrl.mean()),
        "control_p95": p95,
        "lag1": lagm,
        "avg_days": float(tr.days.mean()),
        "first": str(tr.t_in.min()),
        "passed": ok,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), default=str))
