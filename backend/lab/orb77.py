"""Round 77: ORB optimisation grid (432 configs) + published 5-min ORB (Zarattini & Aziz 2023).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.orb77
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.ict66 import bh
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "orb77"
NY = "America/New_York"
ORBS = (5, 15, 30)
ENTRIES = ("break", "candle", "close5")
STOPS = ("opp", "half")
TARGETS = (1.0, 2.0, 3.0, 10.0)
FILTERS = ("none", "atr", "gap")
MKTS = {"US100": "NSXUSD", "US500": "SPXUSD"}


def _exit(h, lo, c, f, last, side, fill, stop, tgt):
    seg = slice(f, last + 1)
    hs = (lo[seg] <= stop) if side > 0 else (h[seg] >= stop)
    ht = (h[seg] >= tgt) if side > 0 else (lo[seg] <= tgt)
    ht[0] = False
    ks = int(np.argmax(hs)) if hs.any() else 10**9
    kt = int(np.argmax(ht)) if ht.any() else 10**9
    return stop if (ks <= kt and ks < 10**9) else tgt if kt < 10**9 else c[last]


def trades(m1: pd.DataFrame, cost: float, inst: str) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    t = loc.index
    mins = np.asarray(t.hour * 60 + t.minute)
    o, h, lo, c = (loc[k].to_numpy() for k in ("open", "high", "low", "close"))
    dates = t.normalize()
    dd = pd.DataFrame({"h": h, "l": lo}, index=dates).groupby(level=0).agg({"h": "max", "l": "min"})
    atr = (dd.h - dd.l).rolling(20).mean().shift(1)
    prev_close = None
    rows: list[dict[str, Any]] = []
    for d, idx in pd.Series(np.arange(len(t)), index=dates).groupby(level=0):
        ii = idx.to_numpy()
        mm = mins[ii]
        pc = prev_close
        before = ii[mm < 960]
        prev_close = c[before[-1]] if len(before) else prev_close
        first = ii[mm == 570]
        end = ii[(mm >= 570) & (mm < 955)]
        if not len(first) or len(end) < 300 or d not in atr.index or np.isnan(atr.loc[d]) or pc is None:
            continue
        last = end[-1]
        open930 = o[first[0]]
        gap = np.sign(open930 - pc)
        for L in ORBS:
            orb = ii[(mm >= 570) & (mm < 570 + L)]
            if len(orb) < L * 0.7:
                continue
            hi, low = h[orb].max(), lo[orb].min()
            w = hi - low
            if w <= 0:
                continue
            atr_ok = 0.05 <= w / atr.loc[d] <= 0.25
            post = ii[(mm >= 570 + L) & (mm < 720)]
            if not len(post):
                continue
            for e in ENTRIES:
                sig = None
                if e == "break":
                    for j in post:
                        up, dn = h[j] > hi, lo[j] < low
                        if up and dn:
                            break
                        if up or dn:
                            side = 1 if up else -1
                            lvl = hi if up else low
                            sig = (j, side, max(o[j], lvl) if up else min(o[j], lvl))
                            break
                elif e == "candle":
                    cl = c[orb[-1]]
                    side = int(np.sign(cl - open930))
                    if side:
                        sig = (post[0], side, o[post[0]])
                else:
                    for j in post:
                        if (mins[j] + 1) % 5:
                            continue
                        side = 1 if c[j] > hi else -1 if c[j] < low else 0
                        if side and j + 1 <= last:
                            sig = (j + 1, side, o[j + 1])
                            break
                if sig is None:
                    continue
                f, side, fill = sig
                for s in STOPS:
                    stop = (low if side > 0 else hi) if s == "opp" else fill - side * 0.5 * w
                    risk = (fill - stop) * side
                    if risk <= 0:
                        continue
                    for k in TARGETS:
                        out = _exit(h, lo, c, f, last, side, fill, stop, fill + side * k * risk)
                        g = (out - fill) * side
                        rows.append(
                            {
                                "inst": inst,
                                "day": d,
                                "orb": L,
                                "side": side,
                                "entry": e,
                                "stop": s,
                                "tgt": k,
                                "atr_ok": atr_ok,
                                "gap_ok": bool(gap == side),
                                "r": (g - cost) / risk,
                                "gross_r": g / risk,
                            }
                        )
    return pd.DataFrame(rows)


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    df = pd.concat([trades(load_m1(v, [2022, 2023, 2024, 2025]), COSTS[k].round_trip, k) for k, v in MKTS.items()])
    df["year"] = pd.DatetimeIndex(df.day).year
    # primary: Zarattini & Aziz 5-min ORB, US100
    z = df[(df.inst == "US100") & (df.orb == 5) & (df.entry == "candle") & (df.stop == "opp") & (df.tgt == 10.0)]
    zp, zt = stats(z[z.year >= 2024].r.to_numpy()), stats(z[z.year <= 2023].r.to_numpy())
    primary = {
        "pre_2022_23": zt,
        "post_2024_25": zp,
        "gross_all": float(z.gross_r.mean()),
        "by_year": {int(y): stats(g.r.to_numpy()) for y, g in z.groupby("year")},
        "passes": bool(
            zp.get("n", 0) >= 200
            and zp["mean_r"] > 0
            and zp["p"] < 0.05
            and (zp["without_top5"] or -1) > 0
            and zt.get("mean_r", -1) > 0
        ),
    }
    cfgs = list(itertools.product(MKTS, ORBS, ENTRIES, STOPS, TARGETS, FILTERS))
    table = []
    sel = {}
    for cfg in cfgs:
        inst, L, e, s, k, flt = cfg
        x = df[(df.inst == inst) & (df.orb == L) & (df.entry == e) & (df.stop == s) & (df.tgt == k)]
        if flt == "atr":
            x = x[x.atr_ok]
        elif flt == "gap":
            x = x[x.gap_ok]
        sel[cfg] = x
        tr = x[x.year <= 2023]
        table.append(
            {
                "cfg": "|".join(map(str, cfg)),
                "train": stats(tr.r.to_numpy()),
                "train_gross": float(tr.gross_r.mean()) if len(tr) else None,
            }
        )
    p = np.array(
        [t["train"].get("p", 1.0) if t["train"].get("n", 0) >= 100 and t["train"]["mean_r"] > 0 else 1.0 for t in table]
    )
    ok = bh(p, 0.10)
    surv = []
    for t, f, cfg in zip(table, ok, cfgs, strict=True):
        t["train_bh"] = bool(f and p[table.index(t)] < 1)
        if t["train_bh"]:
            x = sel[cfg]
            va = stats(x[x.year == 2024].r.to_numpy())
            t["val"] = va
            if va.get("mean_r", -1) > 0 and va["p"] < 0.05:
                t["_cfg"] = cfg
                surv.append(t)
    kk = max(len(surv), 1)
    for t in surv:
        x = sel[t.pop("_cfg")]
        te = stats(x[x.year == 2025].r.to_numpy())
        t["test"] = te
        t["passes"] = bool(
            te.get("n", 0) >= 100
            and te["mean_r"] > 0
            and te["p"] < 0.05 / kk
            and (te["without_top5"] or -1) > 0
            and (te["pf"] or 0) <= 2
            and te["win"] <= 0.7
        )
    n100 = [t for t in table if t["train"].get("n", 0) >= 100]
    res = {
        "round": 77,
        "primary_zarattini": primary,
        "n_configs": len(table),
        "n_train_n100": len(n100),
        "n_train_positive": int(sum(t["train"]["mean_r"] > 0 for t in n100)),
        "n_train_bh": int(sum(t["train_bh"] for t in table)),
        "n_val_survivors": len(surv),
        "passes": [t["cfg"] for t in surv if t.get("passes")],
        "survivors": surv,
        "top10_train": sorted(n100, key=lambda t: t["train"]["mean_r"], reverse=True)[:10],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    (OUT / "table.json").write_text(json.dumps(table, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run()
    pz = r["primary_zarattini"]
    print(
        "ZARATTINI pass", pz["passes"], "pre", pz["pre_2022_23"], "post", pz["post_2024_25"], "gross", pz["gross_all"]
    )
    for y, s in pz["by_year"].items():
        print("  ", y, s.get("n"), round(s.get("mean_r", 0), 3))
    print(
        {k: r[k] for k in ("n_configs", "n_train_n100", "n_train_positive", "n_train_bh", "n_val_survivors", "passes")}
    )
    for t in r["top10_train"]:
        print(
            t["cfg"],
            t["train"]["n"],
            round(t["train"]["mean_r"], 3),
            round(t["train"]["p"], 4),
            round(t["train"]["without_top5"], 3),
            round(t["train_gross"], 3),
        )
    for t in r["survivors"]:
        print("SURV", t["cfg"], t["val"], t.get("test"), t.get("passes"))
