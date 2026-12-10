"""Round 107: IBS mean reversion on the survivorship-free crypto universe of round 51 (pre-registered).

PYTHONPATH=. python -m lab.ibs107
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.survivor51 import universe

OUT = Path(__file__).resolve().parent / "output" / "ibs107"
DATA = Path(__file__).resolve().parent / "output" / "survivor51" / "d"
COST = 0.0018
MAX_DAYS = 5
START, END = pd.Timestamp("2018-01-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")


def ibs(d: pd.DataFrame) -> pd.Series:
    rng = d["high"] - d["low"]
    return (d["close"] - d["low"]) / rng.where(rng > 0)


def trades(d: pd.DataFrame, delisted: bool, lag: int = 0) -> pd.DataFrame:
    c = d["close"]
    px, t = c.to_numpy(), c.index
    v = ibs(d).to_numpy()
    s200 = c.rolling(200).mean().to_numpy()
    out, i, n = [], 200, len(px)
    while i < n - lag - 1:
        if not (px[i] > s200[i] and v[i] < 0.2):
            i += 1
            continue
        e = i + lag
        j = e + 1
        while j < n and j - e < MAX_DAYS and not v[j] > 0.7:
            j += 1
        if j >= n:
            if not delisted:
                break
            j = n - 1
        g = px[j] / px[e] - 1
        out.append({"t_sig": t[i], "i_in": e, "days": j - e, "gross": g, "net": g - COST})
        i = j + 1
    return pd.DataFrame(out)


def run() -> dict[str, Any]:
    data = {f.stem: pd.read_pickle(f) for f in sorted(DATA.glob("*.pkl"))}
    data = {k: v for k, v in data.items() if len(v)}
    uni = universe(data)
    rng = np.random.default_rng(107)
    rows, lagrows, pools = [], [], []
    for s, full in data.items():
        delisted_all = full.index[-1] < END - pd.Timedelta(days=5)
        gap = full.index.to_series().diff() > pd.Timedelta(days=3)
        segs = list(full.groupby(gap.cumsum()))
        for k, (_, d) in enumerate(segs):
            if len(d) < 230:
                continue
            c = d["close"]
            dl = delisted_all and k == len(segs) - 1
            inu = uni[s].reindex(c.index).fillna(False).to_numpy() if s in uni else np.zeros(len(c), bool)
            ok_t = (c.index >= START) & (c.index < END)
            for lag, dest in ((0, rows), (1, lagrows)):
                tr = trades(d, dl, lag)
                if not len(tr):
                    continue
                sig_i = tr.i_in - lag
                tr = tr[inu[sig_i] & ok_t[sig_i]]
                dest.append(tr.assign(sym=s))
                if lag == 0 and len(tr):
                    s200 = c.rolling(200).mean().to_numpy()
                    cand = np.where((c.to_numpy() > s200) & inu & ok_t)[0]
                    cand = cand[cand < len(c) - 2]
                    if len(cand):
                        pools.append((c.to_numpy(), cand, tr.days.to_numpy()))
    tr = pd.concat(rows).sort_values("t_sig").reset_index(drop=True)
    lag = pd.concat(lagrows)
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    halves = [float(tr.net.iloc[:h].mean()), float(tr.net.iloc[h:].mean())]
    ctrl = np.empty(200)
    for m in range(200):
        tot, cnt = 0.0, 0
        for px, cand, hold in pools:
            e = cand[rng.integers(len(cand), size=len(hold))]
            x = np.minimum(e + hold, len(px) - 1)
            tot += float((px[x] / px[e] - 1 - COST).sum())
            cnt += len(hold)
        ctrl[m] = tot / cnt
    p95 = float(np.percentile(ctrl, 95))
    yrs = tr.groupby(tr.t_sig.dt.year).net.mean()
    ok = bool(
        st["n"] >= 500
        and st["mean_r"] > 0
        and st["p"] < 0.01
        and min(halves) > 0
        and (yrs > 0).sum() >= 6
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] > p95
        and lag.net.mean() > 0
    )
    res = {
        "round": 107,
        **st,
        "gross": float(tr.gross.mean()),
        "halves": halves,
        "coins": int(tr.sym.nunique()),
        "years": {int(y): round(v * 100, 2) for y, v in yrs.items()},
        "control_mean": float(ctrl.mean()),
        "control_p95": p95,
        "lag1": float(lag.net.mean()),
        "avg_days": float(tr.days.mean()),
        "passed": ok,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
