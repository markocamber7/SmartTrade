"""Round 76: 'TradeX QuantORB' from a TikTok video, ported from the chart screenshots (no code available).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.orb76
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "orb76"
NY = "America/New_York"
VARIANTS = {"scalp15": ("stop", 0.15), "scalp20": ("stop", 0.20), "confirm": ("close", 1.25)}


def day_trades(m1: pd.DataFrame, cost: float) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    t = loc.index
    mins = t.hour * 60 + t.minute
    o, h, lo, c = (loc[k].to_numpy() for k in ("open", "high", "low", "close"))
    dates = t.normalize()
    dd = pd.DataFrame({"h": h, "l": lo}, index=dates).groupby(level=0).agg({"h": "max", "l": "min"})
    atr = (dd.h - dd.l).rolling(20).mean().shift(1)
    rows: list[dict[str, Any]] = []
    for d, idx in pd.Series(np.arange(len(t)), index=dates).groupby(level=0):
        ii = idx.to_numpy()
        mm = mins[ii]
        orb = ii[(mm >= 570) & (mm < 585)]
        if len(orb) < 10 or d not in atr.index or np.isnan(atr.loc[d]):
            continue
        hi, low = h[orb].max(), lo[orb].min()
        w = hi - low
        if w <= 0:
            continue
        ratio = w / atr.loc[d]
        win = ii[(mm >= 585) & (mm < 720)]
        end = ii[mm < 955]
        if not len(win) or not len(end):
            continue
        last = end[-1]
        for vname, (mode, k) in VARIANTS.items():
            res = None
            if mode == "stop":
                for j in win:
                    side = 1 if h[j] > hi else -1 if lo[j] < low else 0
                    if side == 0:
                        continue
                    if h[j] > hi and lo[j] < low:
                        break  # both sides in one minute: ambiguous, skip day
                    lvl = hi if side > 0 else low
                    fill = max(o[j], lvl) if side > 0 else min(o[j], lvl)
                    res = (j, side, fill, fill - side * 0.77 * w, fill + side * k * w)
                    break
            else:
                for j in win:
                    if mins[j] % 15 != 14:
                        continue
                    side = 1 if c[j] > hi else -1 if c[j] < low else 0
                    if side and j + 1 <= last:
                        fill = o[j + 1]
                        stop = low if side > 0 else hi
                        risk = (fill - stop) * side
                        if risk > 0:
                            res = (j + 1, side, fill, stop, fill + side * k * risk)
                        break
            if res is None:
                continue
            f, side, fill, stop, tgt = res
            risk = (fill - stop) * side
            seg = slice(f, last + 1)
            hs = (lo[seg] <= stop) if side > 0 else (h[seg] >= stop)
            ht = (h[seg] >= tgt) if side > 0 else (lo[seg] <= tgt)
            ht[0] = False
            ks = int(np.argmax(hs)) if hs.any() else 10**9
            kt = int(np.argmax(ht)) if ht.any() else 10**9
            out = stop if (ks <= kt and ks < 10**9) else tgt if kt < 10**9 else c[last]
            g = (out - fill) * side
            rows.append(
                {
                    "day": d,
                    "variant": vname,
                    "atr_ok": bool(0.05 <= ratio <= 0.25),
                    "r": (g - cost) / risk,
                    "gross_r": g / risk,
                }
            )
    return pd.DataFrame(rows)


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    res: dict[str, Any] = {"round": 76}
    for inst, hd in (("US100", "NSXUSD"), ("US500", "SPXUSD")):
        df = day_trades(load_m1(hd, [2022, 2023, 2024, 2025]), COSTS[inst].round_trip)
        df["year"] = pd.DatetimeIndex(df.day).year
        cfgs = {}
        for v in VARIANTS:
            for flt in (False, True):
                x = df[(df.variant == v) & (df.atr_ok | (not flt))]
                cfgs[f"{v}|atr={flt}"] = {
                    "train": stats(x[x.year <= 2023].r.to_numpy()),
                    "train_gross": float(x[x.year <= 2023].gross_r.mean()),
                    "val": stats(x[x.year == 2024].r.to_numpy()),
                    "test": stats(x[x.year == 2025].r.to_numpy()),
                    "all": stats(x.r.to_numpy()),
                }
        res[inst] = cfgs
        if inst == "US100":
            best = max(cfgs, key=lambda k: cfgs[k]["train"].get("mean_r", -9))
            b = cfgs[best]
            te = b["test"]
            res["chosen"] = best
            res["passes"] = bool(
                b["val"].get("mean_r", -1) > 0
                and te.get("n", 0) >= 100
                and te["mean_r"] > 0
                and te["p"] < 0.05
                and (te["without_top5"] or -1) > 0
                and (te["pf"] or 0) <= 2
            )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print("chosen", r["chosen"], "PASS", r["passes"])
    for inst in ("US100", "US500"):
        for k, v in r[inst].items():
            print(
                inst,
                k,
                *[
                    (p, v[p].get("n"), round(v[p].get("mean_r", 0), 3), round(v[p].get("win", 0), 3), v[p].get("pf"))
                    for p in ("train", "val", "test", "all")
                ],
                "gross",
                round(v["train_gross"], 3),
            )
