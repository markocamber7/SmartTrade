"""Informativno: portfelj bez zlata (IBS + TT + vikend gap) pod tipičnim prop pravilima (−10 % ukupno, −5 % dnevno).

PYTHONPATH=. python -m lab.prop217
"""

import numpy as np
import pandas as pd

from lab import gap216 as G
from lab import ibs208 as I

rows = []
for s in I.IDX:
    d = I.daily(s)
    ct = d["close_time"]
    for ts, r, h in I.trades(d, "IBS"):
        if I.A <= ts < I.B:
            j = d.index.get_loc(ts) + h
            rows.append((ct.iloc[j], r / 6))
    wd = ct.dt.tz_convert("America/New_York").dt.weekday.to_numpy()
    c = d["close"].to_numpy()
    for i in range(1, len(c) - 1):
        if I.A <= d.index[i] < I.B and wd[i] == 0 and wd[i - 1] == 4 and wd[i + 1] == 1 and c[i] < c[i - 1]:
            rows.append((ct.iloc[i + 1], (c[i + 1] / c[i] - 1 - I.COST - I.SWAP) / 6))
syms, c2 = G.CLS["forex"]
for s in syms:
    for t in G.trades(s, c2):
        rows.append((t["ts"] + pd.Timedelta(hours=24), t["r"] * 0.01))
df = pd.DataFrame(rows, columns=["t", "x"])
df["day"] = pd.DatetimeIndex(df["t"]).tz_convert("America/New_York").date
daily = df.groupby("day")["x"].sum()
daily = daily[daily.index >= pd.Timestamp("2007-01-01").date()]
x = daily.to_numpy()
n = len(x)
print(
    "dana s trejdom",
    n,
    "najgori dan 1x %",
    round(x.min() * 100, 2),
    "god:",
    round(((1 + x).prod() ** (1 / 20) - 1) * 100, 1),
)


def run(k, start, target, maxloss=0.10, dayloss=0.05, horizon=None):
    eq = 1.0
    end = n if horizon is None else min(n, start + horizon)
    for i in range(start, end):
        r = x[i] * k
        if r <= -dayloss:
            return "dnevni", i - start
        eq *= 1 + r
        if eq <= 1 - maxloss:
            return "pad", i - start
        if target and eq >= 1 + target:
            return "cilj", i - start
    return ("nista" if target else "prezivio"), end - start


per_year = n / 20
print("najgori dani 1x", daily.sort_values().head(5).round(4).to_dict())
for k in (0.5, 0.6, 0.75, 1.0, 1.5, 2.0):
    starts = range(0, n - 1, 3)
    res = [run(k, s, 0.10) for s in starts]
    ok = [d for r, d in res if r == "cilj"]
    fail = sum(r in ("pad", "dnevni") for r, _ in res)
    nis = sum(r == "nista" for r, _ in res)
    # funded: survive 1 year (~ trading days with trades per year)
    surv = [run(k, s, None, horizon=int(per_year)) for s in range(0, n - int(per_year), 3)]
    alive = np.mean([r == "prezivio" for r, _ in surv])
    med = np.median(ok) / per_year * 12 if ok else float("nan")
    print(
        f"k={k}: izazov +10% prije -10%: {len(ok) / len(res) * 100:.0f}% (pad {fail / len(res) * 100:.0f}%, "
        f"ni jedno {nis / len(res) * 100:.0f}%), medijan {med:.1f} mj; funded preživi 12 mj: {alive * 100:.0f}%; "
        f"najgori dan {x.min() * k * 100:.1f}%"
    )
