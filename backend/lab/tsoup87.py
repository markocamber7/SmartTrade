"""Round 87: islero/ICT-NT Turtle Soup (multi-TF liquidity-pool raid, SMA75 daily filter, 2R), ported by hand.

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.tsoup87
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.vp84 import control

OUT = Path(__file__).resolve().parent / "output" / "tsoup87"
NS_MIN = 60 * 10**9
TFS = (("1h", 60), ("15min", 15), ("5min", 5))  # evaluation order at a shared close
SL_SHIFT, RR, SMA_N, POOL_N, RETRIES = 4.0, 2.0, 75, 3, 3


def agg(m1: pd.DataFrame, freq: str) -> pd.DataFrame:
    b = m1.resample(freq, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}
    )
    return b.dropna()


def exit_after(h, lo, f, side, stop, tgt):
    """Hold until stop or target (stop first on ties). Returns (price, index) or (None, None) if data ends."""
    hs = np.flatnonzero(lo[f:] <= stop) if side > 0 else np.flatnonzero(h[f:] >= stop)
    ht = np.flatnonzero(h[f:] >= tgt) if side > 0 else np.flatnonzero(lo[f:] <= tgt)
    ks = hs[0] if len(hs) else None
    kt = ht[0] if len(ht) else None
    if ks is None and kt is None:
        return None, None
    if kt is None or (ks is not None and ks <= kt):
        return stop, f + int(ks)
    return tgt, f + int(kt)


def trades(m1u: pd.DataFrame, cost: float, inst: str) -> pd.DataFrame:
    m1 = m1u.tz_convert("UTC")
    m1.index = m1.index.as_unit("ns")
    t1 = m1.index.asi8
    h1, l1 = m1.high.to_numpy(), m1.low.to_numpy()
    d = agg(m1, "1D")
    d = d[d.index.dayofweek < 5] if len(d) else d
    dts = d.index.asi8
    sma = d.close.rolling(SMA_N).mean().to_numpy()
    dc = d.close.to_numpy()
    tf = {}
    for freq, mn in TFS:
        b = agg(m1, freq)
        tf[mn] = {
            "o": b.open.to_numpy(),
            "h": b.high.to_numpy(),
            "l": b.low.to_numpy(),
            "c": b.close.to_numpy(),
            "tc": b.index.asi8 + mn * NS_MIN,
        }
    H = tf[60]
    # all evaluation events: (close time, tf minutes, bar index), sorted by time then TF order
    order = {60: 0, 15: 1, 5: 2}
    ev = np.concatenate([np.c_[v["tc"], np.full(len(v["tc"]), k), np.arange(len(v["tc"]))] for k, v in tf.items()])
    ev = ev[np.lexsort((np.vectorize(order.get)(ev[:, 1]), ev[:, 0]))]
    rows: list[dict[str, Any]] = []
    busy_until = 0
    tries: dict[tuple, int] = {}
    for tcl, mn, i in ev:
        if tcl < busy_until or i < 3:
            continue
        day0 = tcl - (tcl % (86_400 * 10**9))
        if tcl == day0:  # bar closing exactly at midnight belongs to the previous day
            day0 -= 86_400 * 10**9
        kd = int(np.searchsorted(dts, day0, side="left"))  # days < day0 are complete
        if kd < max(SMA_N, POOL_N):
            continue
        bias = 1 if dc[kd - 1] > sma[kd - 1] else -1
        up_pool = float(d.high.iloc[kd - POOL_N : kd].max())
        dn_pool = float(d.low.iloc[kd - POOL_N : kd].min())
        b = tf[mn]
        o, h, lo, c = (b[k][i - 3 : i + 1][::-1] for k in ("o", "h", "l", "c"))  # newest first
        win_start = b["tc"][i - 3] - mn * NS_MIN
        sig = None
        for side, pool in ((-1, up_pool), (1, dn_pool)):
            if side != bias:
                continue
            if side < 0:
                ok = c[0] < pool and any(c[j] > pool and (o[j:] < pool).any() for j in range(1, 4))
            else:
                ok = c[0] > pool and any(c[j] < pool and (o[j:] > pool).any() for j in range(1, 4))
            if not ok:
                continue
            key = (day0, side, pool)
            if tries.get(key, 0) >= RETRIES:
                continue
            # reuse: a completed 1H bar of this day, before the 4-bar window, closed beyond the pool
            m = (H["tc"] > day0) & (H["tc"] <= win_start)
            if ((H["c"][m] > pool) if side < 0 else (H["c"][m] < pool)).any():
                continue
            kh = int(np.searchsorted(H["tc"], tcl, side="right")) - 1
            hh = H["h"][max(kh - 3, 0) : kh + 1]
            hl = H["l"][max(kh - 3, 0) : kh + 1]
            stop = max(h.max(), hh.max()) + SL_SHIFT if side < 0 else min(lo.min(), hl.min()) - SL_SHIFT
            sig = (side, stop, key)
            break
        if sig is None:
            continue
        side, stop, key = sig
        fill = c[0]
        risk = (fill - stop) * side
        if risk <= 0:
            continue
        f = int(np.searchsorted(t1, tcl))  # first M1 bar starting at/after the close
        if f >= len(t1):
            continue
        tgt = fill + side * RR * risk
        out, jx = exit_after(h1, l1, f, side, stop, tgt)
        if out is None:
            continue
        mir, _ = exit_after(h1, l1, f, -side, fill + side * risk, fill - side * RR * risk)
        tries[key] = tries.get(key, 0) + 1
        busy_until = t1[jx] + NS_MIN
        g = (out - fill) * side
        rows.append(
            {
                "inst": inst,
                "day": pd.Timestamp(day0).tz_localize(None) if pd.Timestamp(day0).tz else pd.Timestamp(day0),
                "tf": int(mn),
                "side": side,
                "hours": (t1[jx] - tcl) / 3.6e12,
                "r": (g - cost) / risk,
                "r0": g / risk,
                "r_mirror": (((mir - fill) * -side - cost) / risk) if mir is not None else np.nan,
            }
        )
    return pd.DataFrame(rows)


def evaluate(x: pd.DataFrame, rng) -> dict[str, Any]:
    yr = pd.DatetimeIndex(x.day).year
    st = stats(x.r.to_numpy())
    xm = x.dropna(subset=["r_mirror"])
    row = {
        "all": st,
        "zero_cost": stats(x.r0.to_numpy()),
        "h1": stats(x[yr <= 2023].r.to_numpy()),
        "h2": stats(x[yr >= 2024].r.to_numpy()),
        "by_year": {int(y): {"n": int((yr == y).sum()), "mean": float(x[yr == y].r.mean())} for y in sorted(set(yr))},
        "by_tf": {int(k): stats(g.r.to_numpy()) for k, g in x.groupby("tf")},
        "median_hours": float(x.hours.median()),
        "control_p95": control(xm.r.to_numpy(), xm.r_mirror.to_numpy(), rng),
    }
    a = (pd.DatetimeIndex(x.day) >= "2025-01-01") & (pd.DatetimeIndex(x.day) <= "2025-10-20")
    row["author_period"] = stats(x[a].r.to_numpy())
    row["author_period_zero_cost"] = stats(x[a].r0.to_numpy())
    row["pass"] = bool(
        st.get("n", 0) >= 100
        and st["mean_r"] > 0
        and st["p"] < 0.05
        and row["h1"].get("n", 0)
        and row["h1"]["mean_r"] > 0
        and row["h2"].get("n", 0)
        and row["h2"]["mean_r"] > 0
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] > row["control_p95"]
    )
    return row


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(87)
    yrs = [2022, 2023, 2024, 2025]
    res: dict[str, Any] = {"round": 87}
    for inst, hd in (("US500", "SPXUSD"), ("US100", "NSXUSD")):
        x = trades(load_m1(hd, yrs), COSTS[inst].round_trip, inst)
        res[inst] = evaluate(x, rng)
        x.to_csv(OUT / f"{inst}_trades.csv", index=False)
    res["US100"]["pass"] = None  # informative only
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str)[:4000])
