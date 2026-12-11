"""Krug 195: Monte Carlo (GBM) direction "prediction" on gold H4, forex D and indices D.

PYTHONPATH=. python -m lab.mc195 <scratchpad>
Pre-registration: docs/EXPERIMENTS.md, Krug 195.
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
from lab.cluster_check import monthly_sum_p

O = Path(__file__).parent / "output"
OUT = O / "mc195.json"
GRID = [(L, H, th) for L in (20, 60, 120) for H in (5, 20) for th in (0.55, 0.60)]
COST = {"zlato": 0.00025, "forex": 0.0001, "indeksi": 0.0002}
K = 36
RNG = np.random.default_rng(195)


def closes(sp: Path) -> dict[str, dict[str, pd.Series]]:
    g = pd.read_pickle(O / "hunt140" / "PAXGUSDT_H4.pkl")["close"].astype(float)
    g = g[(g.index < "2026-12-01") & (g.index.weekday < 5)]
    px, _ = T.load(sp / "fred73")
    fx = {
        c: px[c].loc["1990-01-01":"2026-11-30"].dropna()
        for c in ("EUR", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "NOK")
    }
    ix = hunt138.data(sp, "indeksi")
    ind = {k: ix[k]["close"].loc[:"2026-11-30"].dropna() for k in ("NDX", "SPX", "DJIA")}
    return {"zlato": {"PAXG": g}, "forex": fx, "indeksi": ind}


def p_up_mc(mu: float, sd: float, H: int, n: int = 10_000) -> float:
    """Literal Monte Carlo: n GBM log-paths of H steps."""
    z = RNG.standard_normal((n, H))
    end = (mu + sd * z).sum(axis=1)
    return float((end > 0).mean())


def p_up(lr: pd.Series, L: int, H: int) -> pd.Series:
    mu = lr.rolling(L).mean()
    sd = lr.rolling(L).std()
    z = mu * np.sqrt(H) / sd
    return 0.5 * (1 + (z / math.sqrt(2)).apply(math.erf))


def trades(s: pd.Series, L: int, H: int, th: float, cost: float) -> list[tuple[pd.Timestamp, float]]:
    lr = np.log(s).diff()
    pu = p_up(lr, L, H).to_numpy()
    c = s.to_numpy()
    idx = s.index
    out, t, n = [], L + 1, len(s)
    while t + 1 + H < n:
        d = 1 if pu[t] >= th else -1 if pu[t] <= 1 - th else 0
        if d == 0 or not np.isfinite(pu[t]):
            t += 1
            continue
        e, x = t + 1, t + 1 + H
        out.append((idx[e], d * (c[x] / c[e] - 1) - cost))
        t = x
    return out


def stats_(tr: list[tuple[pd.Timestamp, float]], a: pd.Timestamp, b: pd.Timestamp) -> dict:
    sel = [(t, r) for t, r in tr if a <= t < b]
    if len(sel) < 5:
        return {"n": len(sel)}
    r = np.array([x for _, x in sel])
    ms = monthly_sum_p(sel, a, b)
    yrs = max((b - a).days / 365.25, 1e-9)
    return {
        "n": len(sel),
        "mean_pct": round(float(r.mean() * 100), 4),
        "win": round(float((r > 0).mean()), 3),
        "p_month": round(ms["p_month_sum"], 5),
        "cagr_pct": round(float((np.prod(1 + r) ** (1 / yrs) - 1) * 100), 2),
    }


def main() -> None:
    sp = Path(sys.argv[1])
    data = closes(sp)
    # check: analytic p_up equals the literal 10 000-path Monte Carlo
    s = data["zlato"]["PAXG"]
    lr = np.log(s).diff()
    pu = p_up(lr, 60, 5)
    chk = []
    for t in range(200, len(s), max(1, len(s) // 40)):
        mu, sd = lr.iloc[t - 59 : t + 1].mean(), lr.iloc[t - 59 : t + 1].std()
        chk.append(abs(p_up_mc(mu, sd, 5) - pu.iloc[t]))
    print("mc_vs_analytic max abs diff", round(max(chk), 4), flush=True)
    res = {"mc_check_max_diff": max(chk), "rows": []}
    for cls, syms in data.items():
        lo = min(v.index[0] for v in syms.values())
        hi = max(v.index[-1] for v in syms.values())
        cut = lo + (hi - lo) * 0.6
        mid = cut + (hi - cut) / 2
        for L, H, th in GRID:
            tr = sorted(x for v in syms.values() for x in trades(v, L, H, th, COST[cls]))
            row = {
                "klasa": cls,
                "L": L,
                "H": H,
                "theta": th,
                "full": stats_(tr, lo, hi + pd.Timedelta(days=1)),
                "test": stats_(tr, cut, hi + pd.Timedelta(days=1)),
                "h1": stats_(tr, cut, mid),
                "h2": stats_(tr, mid, hi + pd.Timedelta(days=1)),
            }
            t_ = row["test"]
            row["prolaz"] = bool(
                t_.get("mean_pct", -1) > 0
                and t_.get("p_month", 1) < 0.05 / K
                and row["h1"].get("mean_pct", -1) > 0
                and row["h2"].get("mean_pct", -1) > 0
            )
            res["rows"].append(row)
            print(cls, L, H, th, json.dumps(row["test"]), "PROLAZ" if row["prolaz"] else "", flush=True)
    OUT.write_text(json.dumps(res, indent=1, default=str))
    print("MC195_DONE", sum(r["prolaz"] for r in res["rows"]), "prolaza", flush=True)


if __name__ == "__main__":
    main()
