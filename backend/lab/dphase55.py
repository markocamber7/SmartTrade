"""Round 55: locked grid of 36 readings of the D-phase system, selected on 2022-23, checked on 2024-25.

Every CISD entry (day, direction, quarter) and its outcome for both targets is computed once per market; the 36
readings are filters over that event table.

    PYTHONPATH=. python -m lab.dphase55
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import COSTS
from engine.data import load_m1
from engine.stats import p_value_positive_mean
from lab import dphase53 as D

OUT = Path(__file__).resolve().parent / "output" / "dphase55"
MARKETS = ["XAUUSD", "EURUSD", "GBPUSD", "US500", "US100"]
SPLIT = pd.Timestamp("2024-01-01")
GRID = list(itertools.product(["none", "week"], ["sweep_close", "sweep", "mid"], ["Q2", "Q3", "Q23"], ["prev", "2R"]))
ALPHA = 0.05 / 3


def day_flags(day: pd.DataFrame, week: pd.DataFrame, d: pd.Timestamp) -> dict[str, Any]:
    pos = day.index.get_loc(d)
    y, yy = day.iloc[pos - 1], day.iloc[pos - 2]
    mid = (y["high"] + y["low"]) / 2
    f: dict[str, Any] = {
        "long": {
            "sweep_close": bool(y["low"] < yy["low"] and y["close"] > y["open"]),
            "sweep": bool(y["low"] < yy["low"]),
            "mid": bool(y["close"] > mid),
            "prev": float(y["high"]),
        },
        "short": {
            "sweep_close": bool(y["high"] > yy["high"] and y["close"] < y["open"]),
            "sweep": bool(y["high"] > yy["high"]),
            "mid": bool(y["close"] < mid),
            "prev": float(y["low"]),
        },
    }
    b = D.bias(day, week, d)
    for side in ("long", "short"):
        w = b[f"w_{side}"]
        f[side]["week"] = w
    return f


def events(sym: str) -> pd.DataFrame:
    m1, day, week = D.prepare(load_m1(sym))
    c = COSTS[sym]
    by_day = dict(tuple(m1.groupby("sday")))
    rows = []
    for d in day.index[2:]:
        if day.at[d, "dow"] == 0 or d not in by_day:
            continue
        m1d = by_day[d]
        m5 = D._m5(m1d)
        fl = day_flags(day, week, d)
        for direction, side in ((1, "long"), (-1, "short")):
            for qe in (2, 3):
                sig = D.cisd_entry(m5, qe, direction, None)
                if sig is None:
                    continue
                pre = m1d[m1d.index < sig["i"] + pd.Timedelta(minutes=5)]
                f = fl[side]
                prev_reached = pre["high"].max() >= f["prev"] if direction > 0 else pre["low"].min() <= f["prev"]
                w = f["week"]
                week_ok = False
                if w is not None:
                    wk = m1[(m1["sday"] >= d - pd.Timedelta(days=int(d.dayofweek))) & (m1.index < sig["i"])]
                    week_ok = bool(
                        (wk["low"].min() >= w["invalid"]) if direction > 0 else (wk["high"].max() <= w["invalid"])
                    )
                t_prev = None if prev_reached else D.trade(m1d, sig, direction, f["prev"], sym)
                after = m1d[m1d.index >= sig["i"] + pd.Timedelta(minutes=5)]
                t_2r = None
                if not after.empty:
                    o = float(after["open"].iloc[0])
                    if direction > 0:
                        entry = o + c.spread + c.slippage
                        tgt = entry + 2 * (entry - sig["stop"])
                    else:
                        entry = o - c.slippage
                        tgt = entry - 2 * (sig["stop"] + c.spread - entry) - c.spread
                    t_2r = D.trade(m1d, sig, direction, tgt, sym)
                rows.append(
                    {
                        "sym": sym, "day": d, "side": side, "q": qe, "t": sig["i"],
                        "sweep_close": f["sweep_close"], "sweep": f["sweep"], "mid": f["mid"], "week": week_ok,
                        "r_prev": t_prev["r"] if t_prev else np.nan, "r_2R": t_2r["r"] if t_2r else np.nan,
                    }
                )  # fmt: skip
    return pd.DataFrame(rows)


def select(ev: pd.DataFrame, cfg: tuple[str, str, str, str]) -> pd.Series:
    wk, dd, qs, tg = cfg
    m = ev[dd].astype(bool)
    if wk == "week":
        m &= ev["week"].astype(bool)
    m &= ev["q"].isin({"Q2": [2], "Q3": [3], "Q23": [2, 3]}[qs])
    sub = ev[m].sort_values("t").groupby(["sym", "day", "side"]).head(1)  # first quarter only, one trade/day/side
    return sub[f"r_{tg}"].dropna().set_axis(sub.loc[sub[f"r_{tg}"].notna(), "t"].to_numpy())


def stats(r: pd.Series) -> dict[str, Any]:
    a = r.to_numpy()
    if len(a) == 0:
        return {"n": 0}
    return {
        "n": int(len(a)),
        "mean_r": round(float(a.mean()), 3),
        "win": round(float((a > 0).mean()), 3),
        "p": round(float(p_value_positive_mean(a)), 4),
        "no_top5": round(float(np.sort(a)[:-5].mean()), 3) if len(a) > 5 else None,
    }


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    ev = pd.concat([events(s) for s in MARKETS], ignore_index=True)
    ev["t"] = pd.to_datetime(ev["t"]).dt.tz_localize(None) if ev["t"].dt.tz is not None else ev["t"]
    train, hold = ev[ev["t"] < SPLIT], ev[ev["t"] >= SPLIT]
    table = []
    for cfg in GRID:
        st = stats(select(train, cfg))
        table.append({"cfg": "/".join(cfg), **st})
    ranked = sorted([x for x in table if x["n"] >= 60], key=lambda x: x["mean_r"], reverse=True)
    picks = ranked[:3]
    results = []
    for p in picks:
        cfg = tuple(p["cfg"].split("/"))
        h = select(hold, cfg)  # type: ignore[arg-type]
        hs = stats(h)
        sub = hold.copy()
        per = {}
        for s in MARKETS:
            rs = select(sub[sub["sym"] == s], cfg)  # type: ignore[arg-type]
            per[s] = round(float(rs.mean()), 3) if len(rs) else None
        pos_markets = sum(1 for v in per.values() if v is not None and v > 0)
        ok = bool(
            hs["n"] >= 50 and hs["mean_r"] > 0 and hs["p"] < ALPHA and (hs["no_top5"] or -1) > 0 and pos_markets >= 3
        )
        results.append({"cfg": p["cfg"], "train": p, "holdout": hs, "holdout_by_market": per, "pass": ok})
        print(json.dumps(results[-1]), flush=True)
    rep = {
        "round": 55,
        "alpha": ALPHA,
        "events": int(len(ev)),
        "train_table": sorted(table, key=lambda x: x.get("mean_r", -9), reverse=True),
        "picks": results,
        "passed": [r["cfg"] for r in results if r["pass"]],
        "train_positive": sum(1 for x in table if x.get("n", 0) >= 60 and x["mean_r"] > 0),
    }
    (OUT / "report.json").write_text(json.dumps(rep, indent=2, default=str))
    return rep


if __name__ == "__main__":
    run()
