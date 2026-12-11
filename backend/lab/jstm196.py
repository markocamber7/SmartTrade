"""Krug 196: je-suis-tm London Breakout and Dual Thrust, ported by hand, on Binance EURUSDT / PAXGUSDT 1m.

PYTHONPATH=. python -m lab.jstm196
Pre-registration: docs/EXPERIMENTS.md, Krug 196.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab.cluster_check import monthly_sum_p
from lab.of193 import minutes

OUT = Path(__file__).parent / "output" / "jstm196.json"
SYMS = {"EURUSDT": 0.00016, "PAXGUSDT": 0.00025}
K = 4


def london(m: pd.DataFrame, cost: float) -> list[tuple[pd.Timestamp, float]]:
    out = []
    for _, d in m.groupby(m.index.normalize()):
        h = d.index.hour
        asia = d["close"][h == 7]
        if len(asia) < 30:
            continue
        up, lo = asia.max(), asia.min()
        win = d[(h == 8) & (d.index.minute < 30)]
        side = entry = 0
        t0 = None
        for t, p in win["close"].items():
            if p > up and p - up <= 0.009 * p:
                side, entry, t0 = 1, p, t
                break
            if p < lo and lo - p <= 0.009 * p:
                side, entry, t0 = -1, p, t
                break
        if not side:
            continue
        after = d[(d.index > t0) & (h < 17)]["close"]
        x = after.iloc[-1] if len(after) else entry
        for p in after:
            if abs(p - entry) >= 0.0045 * entry:
                x = p
                break
        out.append((t0, side * (x / entry - 1) - cost))
    return out


def dual_thrust(m: pd.DataFrame, cost: float) -> list[tuple[pd.Timestamp, float]]:
    s = m[(m.index.hour >= 8) & (m.index.hour < 17)]["close"]
    days = [(k, g) for k, g in s.groupby(s.index.normalize()) if len(g) > 300]
    hist = []  # (open, high, low, close) of previous sessions
    out = []
    for _, g in days:
        if len(hist) >= 5:
            hh = max(x[1] for x in hist[-5:])
            ll = min(x[2] for x in hist[-5:])
            hc = max(x[3] for x in hist[-5:])
            lc = min(x[3] for x in hist[-5:])
            rng = max(hh - lc, hc - ll)
            o = g.iloc[0]
            up, dn = o + 0.5 * rng, o - 0.5 * rng
            pos, entry, t0 = 0, 0.0, None
            for t, p in g.items():
                want = 1 if p > up else -1 if p < dn else pos
                if want != pos:
                    if pos:
                        out.append((t0, pos * (p / entry - 1) - cost))
                    pos, entry, t0 = want, p, t
            if pos:
                out.append((t0, pos * (g.iloc[-1] / entry - 1) - cost))
        hist.append((g.iloc[0], g.max(), g.min(), g.iloc[-1]))
    return out


def summ(tr, a, b) -> dict:
    sel = [(t, r) for t, r in tr if a <= t < b]
    if len(sel) < 5:
        return {"n": len(sel)}
    r = np.array([x for _, x in sel])
    yrs = (b - a).days / 365.25
    return {
        "n": len(sel),
        "mean_pct": round(float(r.mean() * 100), 4),
        "win": round(float((r > 0).mean()), 3),
        "p_month": round(monthly_sum_p(sel, a, b)["p_month_sum"], 5),
        "cagr_pct": round(float((np.prod(1 + r) ** (1 / yrs) - 1) * 100), 2),
    }


def main() -> None:
    res = []
    for sym, cost in SYMS.items():
        m = minutes(sym)
        a, b = m.index[0].normalize(), m.index[-1].normalize() + pd.Timedelta(days=1)
        mid = a + (b - a) / 2
        for name, fn in (("LB", london), ("DT", dual_thrust)):
            tr = fn(m, cost)
            row = {"strat": name, "sym": sym, "full": summ(tr, a, b), "h1": summ(tr, a, mid), "h2": summ(tr, mid, b)}
            f = row["full"]
            row["prolaz"] = bool(
                f.get("n", 0) >= 100
                and f.get("mean_pct", -1) > 0
                and f.get("p_month", 1) < 0.05 / K
                and row["h1"].get("mean_pct", -1) > 0
                and row["h2"].get("mean_pct", -1) > 0
            )
            res.append(row)
            print(
                name,
                sym,
                json.dumps(f),
                row["h1"].get("mean_pct"),
                row["h2"].get("mean_pct"),
                row["prolaz"],
                flush=True,
            )
    OUT.write_text(json.dumps(res, indent=1))
    print("JSTM196_DONE", sum(r["prolaz"] for r in res), flush=True)


if __name__ == "__main__":
    main()
