"""Krug 149: tjedan isteka opcija (O1 long OpEx tjedan, O2 short tjedan nakon) na NDX, replikacija SPX + DJIA.

PYTHONPATH=. python -m lab.opex149 <scratchpad>  → lab/output/opex149.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read

COST, SWAP = 0.0003, 0.0002
START, END = pd.Timestamp("2014-01-01"), pd.Timestamp("2026-12-01")
ALPHA = 0.025


def third_fridays(a: pd.Timestamp, b: pd.Timestamp) -> list[pd.Timestamp]:
    out = []
    for m in pd.period_range(a, b, freq="M"):
        d = pd.Timestamp(m.start_time)
        first_fri = d + pd.Timedelta(days=(4 - d.weekday()) % 7)
        out.append(first_fri + pd.Timedelta(days=14))
    return out


def last_le(idx: pd.DatetimeIndex, t: pd.Timestamp) -> int | None:
    i = int(idx.searchsorted(t, side="right")) - 1
    return i if i >= 0 else None


def windows(c: pd.Series, rule: str) -> list[tuple[int, int]]:
    idx = c.index
    out = []
    for f in third_fridays(idx[0], idx[-1]):
        x = last_le(idx, f)
        if x is None or (f - idx[x]).days > 3:
            continue
        if rule == "O1":
            e = last_le(idx, f - pd.Timedelta(days=7))
            pair = (e, x)
        else:
            e2 = last_le(idx, f + pd.Timedelta(days=7))
            pair = (x, e2)
        if pair[0] is None or pair[1] is None or pair[1] <= pair[0] or pair[1] >= len(idx):
            continue
        if f + pd.Timedelta(days=7) > idx[-1] and rule == "O2":
            continue
        out.append(pair)
    return out


def net(c: np.ndarray, idx: pd.DatetimeIndex, e: int, x: int, d: int) -> float:
    nights = (idx[x] - idx[e]).days
    return d * (c[x] / c[e] - 1) - COST - SWAP * nights


def run(c: pd.Series, rule: str) -> list[tuple[pd.Timestamp, float, int]]:
    c = c[(c.index >= START) & (c.index < END)]
    d = 1 if rule == "O1" else -1
    v, idx = c.to_numpy(), c.index
    return [(idx[e], net(v, idx, e, x, d), x - e) for e, x in windows(c, rule)]


def control(c: pd.Series, rule: str, trades: list, rng: np.random.Generator, k: int = 1000) -> np.ndarray:
    c = c[(c.index >= START) & (c.index < END)]
    v, idx = c.to_numpy(), c.index
    d = 1 if rule == "O1" else -1
    lens = [n for _, _, n in trades]
    out = np.empty(k)
    for j in range(k):
        r = []
        for n in lens:
            e = int(rng.integers(0, len(v) - n))
            r.append(net(v, idx, e, e + n, d))
        out[j] = np.mean(r)
    return out


def summary(tr: list) -> dict:
    r = np.array([x for _, x, _ in tr])
    s = np.sort(r)
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    h = len(r) // 2
    return {
        "n": len(r),
        "mean_pct": float(r.mean() * 100),
        "p": float(p_value_positive_mean(r)),
        "win": float((r > 0).mean()),
        "pf": float(pos / neg) if neg else None,
        "half1_pct": float(r[:h].mean() * 100),
        "half2_pct": float(r[h:].mean() * 100),
        "no_top5_pct": float(s[:-5].mean() * 100),
    }


def main(scratch: str) -> None:
    sp = Path(scratch)
    ndx = read(sp / "fred81", "NASDAQ100")
    reps = {"SPX": read(sp / "fred81", "SP500"), "DJIA": read(sp / "fred102", "DJIA")}
    rng = np.random.default_rng(149)
    res = {}
    for rule in ("O1", "O2"):
        tr = run(ndx, rule)
        s = summary(tr)
        ctrl = control(ndx, rule, tr, rng)
        s["ctrl_mean_pct"], s["ctrl_p95_pct"] = float(ctrl.mean() * 100), float(np.percentile(ctrl, 95) * 100)
        rep = [x for c in reps.values() for _, x, _ in run(c, rule)]
        s["rep_n"], s["rep_mean_pct"] = len(rep), float(np.mean(rep) * 100)
        s["passes"] = bool(
            s["n"] >= 100
            and s["mean_pct"] > 0
            and s["p"] < ALPHA
            and s["half1_pct"] > 0
            and s["half2_pct"] > 0
            and s["no_top5_pct"] > 0
            and s["mean_pct"] > s["ctrl_p95_pct"]
            and s["rep_mean_pct"] > 0
        )
        s["manual_check"] = s["win"] > 0.7 or (s["pf"] or 0) > 2
        res[rule] = s
        print(rule, json.dumps(s))
    (Path(__file__).parent / "output" / "opex149.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
