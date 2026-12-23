"""Krug 174: povratak omjera parova indeksa (z-vrijednost log-omjera), odabir parova na treningu 2002–2013.

PYTHONPATH=. python -m lab.pairs174 <scratchpad>  → lab/output/pairs174.json
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read

O = Path(__file__).parent / "output"
SRC = {"NDX": ("fred81", "NASDAQ100"), "NIKKEI": ("fred92", "NIKKEI225")}
SRC |= {c: ("fred100", f"NASDAQNQ{c}LC") for c in ("AU", "CA", "CH", "DE", "FR", "GB", "HK", "KR")}
TRAIN = ("2002-01-01", "2014-01-01")
TEST = ("2014-01-01", "2026-12-01")
COST, SWAP, HOLD = 0.0006, 0.0004, 20


def prices(sp: Path) -> pd.DataFrame:
    px = pd.DataFrame({k: read(sp / d, s) for k, (d, s) in SRC.items()})
    px = px[(px.index >= "2001-01-01") & (px.index < TEST[1])]
    return px.ffill().dropna()


def select(px: pd.DataFrame) -> list[tuple[str, str, float]]:
    w = np.log(px[(px.index >= TRAIN[0]) & (px.index < TRAIN[1])].resample("W-FRI").last()).diff().dropna()
    c = w.corr()
    return [(a, b, float(c.loc[a, b])) for a, b in itertools.combinations(px.columns, 2) if c.loc[a, b] >= 0.7]


def trades(pa: pd.Series, pb: pd.Series, L: int, k: float) -> list[dict]:
    r = np.log(pa / pb)
    z = ((r - r.rolling(L).mean()) / r.rolling(L).std()).to_numpy()
    a, b, idx = pa.to_numpy(), pb.to_numpy(), pa.index
    out, t, n = [], L, len(r)
    while t < n - 2:
        if not np.isfinite(z[t]) or abs(z[t]) <= k:
            t += 1
            continue
        d = -1 if z[t] > 0 else 1  # +1 = long A / short B
        e = t + 1
        x = e
        while x < n - 1 and x - e < HOLD and np.sign(z[x]) == np.sign(z[t]):
            x += 1
        gross = d * ((a[x] / a[e] - 1) - (b[x] / b[e] - 1))
        nights = (idx[x] - idx[e]).days
        out.append({"t_sig": idx[t], "net": gross - COST - SWAP * nights, "days": nights})
        t = x + 1
    return out


def evaluate(px: pd.DataFrame, pairs: list, L: int, k: float, lo: str, hi: str) -> dict:
    tr = []
    for a, b, _ in pairs:
        tr += [dict(x, pair=f"{a}/{b}") for x in trades(px[a], px[b], L, k) if lo <= str(x["t_sig"].date()) < hi]
    if not tr:
        return {"n": 0}
    t = pd.DataFrame(tr)
    m = t.groupby(t.t_sig.dt.to_period("M")).net.sum()
    m = m.reindex(pd.period_range(lo, pd.Timestamp(hi) - pd.Timedelta(days=1), freq="M"), fill_value=0.0)
    pos, neg = t.net[t.net > 0].sum(), -t.net[t.net < 0].sum()
    mid = "2020-01-01"
    return {
        "n": len(t),
        "mean_pct": float(t.net.mean() * 100),
        "win": float((t.net > 0).mean()),
        "pf": float(pos / neg) if neg else None,
        "p_month_sum": float(p_value_positive_mean(m.to_numpy())),
        "halves_pct": [float(t.net[t.t_sig < mid].mean() * 100), float(t.net[t.t_sig >= mid].mean() * 100)],
        "avg_days": float(t.days.mean()),
        "by_pair_pct": {p: [int(len(g)), float(g.net.mean() * 100)] for p, g in t.groupby("pair")},
        "by_year_pct": {int(y): float(v * 100) for y, v in t.groupby(t.t_sig.dt.year).net.mean().items()},
    }


def main(scratch: str) -> None:
    px = prices(Path(scratch))
    pairs = select(px)
    print("parovi", [(a, b, round(c, 2)) for a, b, c in pairs])
    res: dict = {"pairs": pairs, "train": {}, "test": {}}
    for L in (10, 20, 60):
        for k in (1.5, 2.0, 2.5):
            key = f"L{L}_k{k}"
            res["train"][key] = evaluate(px, pairs, L, k, *TRAIN)
            res["test"][key] = evaluate(px, pairs, L, k, *TEST)
            te = res["test"][key]
            print(
                key,
                "trening",
                round(res["train"][key].get("mean_pct", 0), 3),
                "test",
                {x: te.get(x) for x in ("n", "mean_pct", "win", "pf", "p_month_sum", "halves_pct")},
            )
    te = res["test"]["L20_k2.0"]
    rob = sum(v.get("mean_pct", -1) > 0 for v in res["test"].values())
    ok = te["n"] >= 100 and te["mean_pct"] > 0 and te["p_month_sum"] < 0.05 and min(te["halves_pct"]) > 0 and rob >= 6
    sus = (te["pf"] or 0) > 2 or te["win"] > 0.7
    res["robust"] = rob
    res["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao"
    print("robusnost", rob, "/9 →", res["verdict"])
    (O / "pairs174.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1])
