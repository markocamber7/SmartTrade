"""Krug 167: put spread, iron condor i short strangle na indeksima (Black-Scholes, konzervativni skew).

PYTHONPATH=. python -m lab.opt167 <scratchpad>  → lab/output/opt167.json
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab.orb49 import stats
from lab.putwrite145 import DAYS, PAIRS
from lab.rsi81 import read

O = Path(__file__).parent / "output"
LEG_COST = 0.0005


def _n(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(cp: str, s: float, k: float, sig: float, t: float) -> float:
    if sig <= 0 or t <= 0:
        return max(0.0, (s - k) if cp == "c" else (k - s))
    d1 = (math.log(s / k) + 0.5 * sig * sig * t) / (sig * math.sqrt(t))
    d2 = d1 - sig * math.sqrt(t)
    return s * _n(d1) - k * _n(d2) if cp == "c" else k * _n(-d2) - s * _n(-d1)


def legs(v: str, s: float, iv: float, t: float) -> list[tuple[int, str, float]]:
    """(+1 kupljeno / −1 prodano, put/call, strike)."""
    m = iv * math.sqrt(t)
    if v == "V1":
        return [(-1, "p", 0.97 * s), (1, "p", 0.92 * s)]
    if v == "V2":
        return [(-1, "p", s * (1 - m)), (-1, "c", s * (1 + m)), (1, "p", s * (1 - 2 * m)), (1, "c", s * (1 + 2 * m))]
    return [(-1, "p", s * (1 - m)), (-1, "c", s * (1 + m))]


def cycle_pnl(v: str, s0: float, s1: float, iv: float, t: float, f_sell: float, f_buy: float, cost: float) -> float:
    pnl = 0.0
    for q, cp, k in legs(v, s0, iv, t):
        mult = (0.93 if cp == "p" else 0.85) * f_sell if q < 0 else (1.15 if cp == "p" else 0.93) * f_buy
        prem = bs(cp, s0, k, mult * iv, t)
        pay = max(0.0, (s1 - k) if cp == "c" else (k - s1))
        pnl += q * (pay - prem) - cost * s0
    return pnl / s0 * 100


def run(sp: Path, v: str, f_sell: float = 1.0, f_buy: float = 1.0, cost: float = LEG_COST) -> pd.DataFrame:
    rows = []
    for mkt, ((d1, s1), (d2, s2)) in PAIRS.items():
        df = pd.DataFrame({"px": read(sp / d1, s1), "iv": read(sp / d2, s2)}).dropna()
        df = df[df.index < pd.Timestamp("2026-12-01")]
        idx, i = df.index, 0
        while i < len(df):
            j = idx.searchsorted(idx[i] + pd.Timedelta(days=DAYS))
            if j >= len(df):
                break
            t = (idx[j] - idx[i]).days / 365
            net = cycle_pnl(v, df.px.iloc[i], df.px.iloc[j], df.iv.iloc[i] / 100, t, f_sell, f_buy, cost)
            rows.append({"mkt": mkt, "t": idx[i], "net": net})
            i = j
    return pd.DataFrame(rows).sort_values("t")


def main(scratch: str) -> None:
    sp = Path(scratch)
    out = {}
    for v in ("V1", "V2", "V3"):
        d = run(sp, v)
        r = d.net.to_numpy()
        s = stats(r)
        yrs = d.groupby(d.t.dt.year).net.mean()
        h = len(r) // 2
        eq = (1 + d.net / 100 / 3).cumprod()
        s.update(
            markets={m: float(d.loc[d.mkt == m, "net"].mean()) for m in PAIRS},
            halves=[float(r[:h].mean()), float(r[h:].mean())],
            years_pos=float((yrs > 0).mean()),
            without_top3=float(np.sort(r)[:-3].mean()),
            worst=float(r.min()),
            best=float(r.max()),
            robust=float(run(sp, v, 0.97, 1.03, LEG_COST * 1.5).net.mean()),
            maxdd_pct=float((eq / eq.cummax() - 1).min() * 100),
        )
        out[v] = s
    mask = benjamini_hochberg(np.array([out[v]["p"] for v in out]), 0.05)[0]
    for (v, s), m in zip(out.items(), mask, strict=True):
        s["checks"] = {
            "n>=40": s["n"] >= 40,
            "mean>0": s["mean_r"] > 0,
            "BH": bool(m),
            "markets>0": min(s["markets"].values()) > 0,
            "halves>0": min(s["halves"]) > 0,
            "years60": s["years_pos"] >= 0.6,
            "no_top3>0": s["without_top3"] > 0,
            "robust>0": s["robust"] > 0,
        }
        s["pass"] = all(s["checks"].values())
        print(v, {k: (round(x, 3) if isinstance(x, float) else x) for k, x in s.items() if k not in ("checks",)})
        print("  ", s["checks"], "PROLAZ" if s["pass"] else "pad")
    (O / "opt167.json").write_text(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
