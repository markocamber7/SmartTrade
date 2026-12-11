"""Round 95: funding-rate sentiment contrarian signals on BTC/ETH (Deribit cache from round 59). Pre-registered.

F1: APY7 < thr -> long spot 7 days. F2: APY7 > thr -> short perpetual 7 days (receives funding). Cost 0.18 % round trip.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import lab.carry59 as C
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "fund95"
COST = 0.0018
HOLD = 7
ALPHA = 0.025
RULES = {"F1": (1, 0.0, (-0.05, 0.0, 0.05)), "F2": (-1, 0.50, (0.30, 0.50, 0.70))}


def daily(instr: str) -> pd.DataFrame:
    df = C.fetch(instr)
    d = pd.DataFrame(
        {
            "spot": df["index_price"].resample("1D").last(),
            "perp": df["perp"].resample("1D").last(),
            "fund": df["interest_1h"].resample("1D").sum(),
        }
    ).dropna()
    d["apy7"] = d["fund"].rolling(7).mean() * 365
    return d


def trades(d: pd.DataFrame, side: int, thr: float) -> pd.DataFrame:
    a = d["apy7"].to_numpy()
    spot, perp, fund = d["spot"].to_numpy(), d["perp"].to_numpy(), d["fund"].to_numpy()
    rows, i, n = [], 7, len(d)
    while i < n - HOLD:
        hit = a[i] < thr if side > 0 else a[i] > thr
        if not hit:
            i += 1
            continue
        j = i + HOLD
        if side > 0:
            gross = spot[j] / spot[i] - 1
        else:
            gross = -(perp[j] / perp[i] - 1) + float(fund[i + 1 : j + 1].sum())
        rows.append({"t": d.index[i], "gross": gross, "net": gross - COST})
        i = j
    return pd.DataFrame(rows)


def control(d: pd.DataFrame, side: int, k: int, rng, n_perm: int = 1000) -> np.ndarray:
    spot, perp, fund = d["spot"].to_numpy(), d["perp"].to_numpy(), d["fund"].to_numpy()
    cf = np.concatenate([[0.0], np.cumsum(fund)])
    out = np.empty(n_perm)
    for m in range(n_perm):
        e = rng.integers(7, len(d) - HOLD, size=k)
        x = e + HOLD
        if side > 0:
            r = spot[x] / spot[e] - 1
        else:
            r = -(perp[x] / perp[e] - 1) + (cf[x + 1] - cf[e + 1])
        out[m] = np.mean(r - COST)
    return out


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(95)
    data = {i.split("-")[0]: daily(i) for i in C.INSTR}
    res: dict[str, Any] = {"round": 95}
    for name, (side, thr, plat) in RULES.items():
        per = {s: trades(d, side, thr) for s, d in data.items()}
        allt = pd.concat([t.assign(sym=s) for s, t in per.items() if len(t)]).sort_values("t").reset_index(drop=True)
        st = stats(allt.net.to_numpy())
        half = len(allt) // 2
        ctrl = np.mean([control(d, side, max(len(per[s]), 1), rng) for s, d in data.items()], axis=0)
        p95 = float(np.percentile(ctrl, 95))
        plateau = {}
        for th in plat:
            x = pd.concat([trades(d, side, th) for d in data.values()])
            plateau[str(th)] = float(x.net.mean()) if len(x) else None
        sym_mean = {s: (float(t.net.mean()) if len(t) else None) for s, t in per.items()}
        h = [float(allt.net.iloc[:half].mean()), float(allt.net.iloc[half:].mean())]
        ok = bool(
            st["n"] >= 30
            and st["mean_r"] > 0
            and st["p"] < ALPHA
            and min(h) > 0
            and all(v is not None and v > 0 for v in sym_mean.values())
            and (st["without_top5"] or -1) > 0
            and st["mean_r"] > p95
            and sum(v is not None and v > 0 for v in plateau.values()) >= 2
        )
        yrs = allt.groupby(allt.t.dt.year).net.agg(["count", "mean"])
        res[name] = {
            **{k: v for k, v in st.items()},
            "gross_mean": float(allt.gross.mean()),
            "halves": h,
            "by_symbol": sym_mean,
            "n_by_symbol": {s: len(t) for s, t in per.items()},
            "control_mean": float(ctrl.mean()),
            "control_p95": p95,
            "plateau": plateau,
            "by_year": {int(y): [int(r["count"]), round(r["mean"] * 100, 2)] for y, r in yrs.iterrows()},
            "pass": ok,
        }
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run()
    for k in RULES:
        print(k, json.dumps(r[k], default=str))
