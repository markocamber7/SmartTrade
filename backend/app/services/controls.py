"""Control trades: is the strategy better than chance, with the same risk and the same exits?

1. Suprotni smjer (mirror): the same entry bar, the same stop and target distance, the opposite direction. Without a
   directional edge the strategy and its mirror have the same expected R; a real edge shows as strategy > mirror
   (paired, one-sided test).
2. Nasumično vrijeme (random time): every trade re-entered at random bars of the same period, same direction, same
   stop distance and the same R target; repeated many times. p = share of random runs whose mean R is at least the
   strategy's mean R (permutation p).
Both use the same simulator and costs as the backtest. Entries are market orders on the bar after the decision.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from engine.signals import Signal
from engine.simulator import run_signal


def _risk(sig: Signal) -> float:
    return abs(sig.entry - sig.stop)


def mirror(b, sig: Signal, fill_i: int) -> Signal | None:
    """Opposite-direction market entry decided at the bar before the real fill (same distances)."""
    i = fill_i - 1
    if i < 0 or i >= len(b) - 1:
        return None
    risk = _risk(sig)
    if risk <= 0:
        return None
    ref = float(b.c[i])
    d = -sig.direction
    tgt = None if sig.target is None else ref + d * abs(sig.target - sig.entry)
    return replace(sig, i=i, direction=d, entry_type="market", entry=ref, stop=ref - d * risk, target=tgt, meta={})


def at_random_bar(b, sig: Signal, i: int) -> Signal:
    risk = _risk(sig)
    ref = float(b.c[i])
    d = sig.direction
    tgt = None if sig.target is None else ref + d * abs(sig.target - sig.entry)
    return replace(sig, i=i, entry_type="market", entry=ref, stop=ref - d * risk, target=tgt, meta={})


def run_one(b, sig: Signal | None, cost) -> float | None:
    if sig is None:
        return None
    out = run_signal(b, sig, cost)
    return float(out.trade.r) if out.trade is not None and out.status == "closed" else None


def paired(real: list[float], ctrl: list[float | None]) -> dict:
    """Strategy vs control on the same trades: mean difference and one-sided p (H1: strategy > control)."""
    pairs = [(a, c) for a, c in zip(real, ctrl, strict=False) if a is not None and c is not None]
    n = len(pairs)
    if n < 2:
        return {"n": n, "mean_real": None, "mean_control": None, "diff": None, "p": None}
    d = np.array([a - c for a, c in pairs], float)
    sd = float(d.std(ddof=1))
    if sd == 0:
        p = 0.0 if d.mean() > 0 else 1.0
    else:
        z = float(d.mean()) / (sd / math.sqrt(n))
        p = 0.5 * math.erfc(z / math.sqrt(2))
    return {
        "n": n,
        "mean_real": float(np.mean([a for a, _ in pairs])),
        "mean_control": float(np.mean([c for _, c in pairs])),
        "diff": float(d.mean()),
        "p": p,
    }


def random_time(groups: list[tuple], runs: int = 30, seed: int = 7) -> dict:
    """Permutation test. groups = [(bars, trades, cost, lo_i, hi_i)]: every run re-enters each trade at a random bar of
    its own market inside [lo_i, hi_i) with the same direction, stop distance and R target."""
    real = [float(t.r) for _, trs, _, _, _ in groups for t in trs]
    usable = [g for g in groups if g[4] - g[3] >= 50 and g[1]]
    if len(real) < 5 or not usable:
        return {"runs": 0, "p": None, "mean_real": float(np.mean(real)) if real else None}
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(runs):
        rs = []
        for b, trs, cost, lo, hi in usable:
            for t in trs:
                i = int(rng.integers(lo, hi - 1))
                r = run_one(b, at_random_bar(b, t.signal, i), cost)
                if r is not None:
                    rs.append(r)
        if rs:
            means.append(float(np.mean(rs)))
    m = float(np.mean(real))
    if not means:
        return {"runs": 0, "p": None, "mean_real": m}
    arr = np.array(means)
    return {
        "runs": len(means),
        "mean_real": m,
        "mean_random": float(arr.mean()),
        "random_p5": float(np.percentile(arr, 5)),
        "random_p95": float(np.percentile(arr, 95)),
        "p": float((1 + (arr >= m).sum()) / (1 + len(arr))),
    }
