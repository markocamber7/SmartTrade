"""Round 85: ICT "3-6-9" time model on NQ (TikTok ICT4F) — sweep + NQ/ES SMT 09:27-09:33, CISD/FVG entry, BSL target.

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.ict369_85
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.vp84 import control, exit_px

OUT = Path(__file__).resolve().parent / "output" / "ict369_85"
NY = "America/New_York"
CONTEXTS = ("both", "one", "none")
CONFIRMS = ("cisd", "fvg")
TARGETS = ("bsl", "2r")
PRIMARY = ("both", "cisd", "bsl")
C2 = (505, 566)  # 08:25-09:26
WIN = (567, 573)  # 09:27-09:33
LAST_ENTRY, LAST_BAR = 630, 644  # 10:30, 10:44 (exit on its close = 10:45)


def ny(m1: pd.DataFrame) -> pd.DataFrame:
    x = m1[["open", "high", "low", "close"]].tz_convert(NY)
    x.index = x.index.as_unit("ns")
    return x


def side_signals(d: dict[str, np.ndarray], p: dict[str, np.ndarray], side: int, smt: bool) -> dict[str, Any] | None:
    """One side of one day. Arrays are flipped (negated) for shorts so the logic is written for longs."""
    mm = d["mm"]
    f = (lambda a: a) if side > 0 else (lambda a: -a)
    o, c = f(d["open"]), f(d["close"])
    h, lo = (f(d["high"]), f(d["low"])) if side > 0 else (f(d["low"]), f(d["high"]))
    ph, pl = (f(p["high"]), f(p["low"])) if side > 0 else (f(p["low"]), f(p["high"]))
    c2 = (mm >= C2[0]) & (mm <= C2[1])
    w = (mm >= WIN[0]) & (mm <= WIN[1])
    if c2.sum() < 40 or w.sum() < 5 or p["c2"].sum() < 40 or p["w"].sum() < 5:
        return None
    prev_l, bsl = lo[c2].min(), h[c2].max()
    sw = np.flatnonzero(w & (lo < prev_l))
    if not len(sw):
        return None
    if smt and pl[p["w"]].min() < pl[p["c2"]].min():
        return None
    s = int(sw[0])
    k926 = np.flatnonzero(mm == 566)
    i00, i822 = np.flatnonzero(mm == 0), np.flatnonzero(mm == 502)
    if not len(k926) or not len(i00) or not len(i822):
        ctx = None
    else:
        px = c[k926[0]]
        below = int(px < o[i00[0]]) + int(px < o[i822[0]])
        ctx = below
    start = int(np.flatnonzero(mm >= WIN[0])[0])
    last = int(np.flatnonzero(mm <= LAST_BAR)[-1])
    out: dict[str, Any] = {"ctx": ctx, "bsl": bsl, "start": start, "last": last, "sweep": s}
    # CISD
    for j in range(s, len(mm)):
        if mm[j] > LAST_ENTRY or j + 1 > last:
            break
        seg = lo[start : j + 1]
        lb = start + int(np.argmin(seg))
        bear = [k for k in range(lb, max(start - 30, 0) - 1, -1) if c[k] < o[k]]
        if not bear:
            continue
        if j >= lb and c[j] > o[bear[0]] and j > bear[0]:
            out["cisd"] = (j + 1, float(o[j + 1]), float(lo[start : j + 1].min()))
            break
    # FVG
    for k in range(s + 2, len(mm)):
        if mm[k] > LAST_ENTRY:
            break
        lb = start + int(np.argmin(lo[start : k + 1]))
        if k - 2 >= lb and lo[k] > h[k - 2]:
            top, stop = lo[k], float(lo[start : k + 1].min())
            for e in range(k + 1, last + 1):
                if mm[e] > LAST_ENTRY:
                    break
                if lo[e] <= top:
                    out["fvg"] = (e, float(min(o[e], top)), stop)
                    break
            break
    return out


def day_trades(main: pd.DataFrame, peer: pd.DataFrame, cost: float, inst: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    pg = dict(list(peer.groupby(peer.index.date)))
    for day, g in main.groupby(main.index.date):
        if day not in pg:
            continue
        q = pg[day]
        mm = np.asarray(g.index.hour * 60 + g.index.minute)
        pm = np.asarray(q.index.hour * 60 + q.index.minute)
        if mm.max() < LAST_BAR or (mm >= WIN[0]).sum() < 60:
            continue
        d = {k: g[k].to_numpy(float) for k in ("open", "high", "low", "close")} | {"mm": mm}
        p = {k: q[k].to_numpy(float) for k in ("high", "low")}
        p["c2"] = (pm >= C2[0]) & (pm <= C2[1])
        p["w"] = (pm >= WIN[0]) & (pm <= WIN[1])
        H, L, C = d["high"], d["low"], d["close"]
        for smt in (True, False):
            for side in (1, -1):
                sig = side_signals(d, p, side, smt)
                if sig is None:
                    continue
                for conf in CONFIRMS:
                    if conf not in sig:
                        continue
                    e, fill_f, stop_f = sig[conf]
                    fill, stop = fill_f * side, stop_f * side
                    bsl = sig["bsl"] * side
                    risk = (fill - stop) * side
                    if risk <= 0:
                        continue
                    for tg in TARGETS:
                        tgt = bsl if tg == "bsl" else fill + side * 2 * risk
                        k = (tgt - fill) * side / risk
                        if k < 1:
                            continue
                        out = exit_px(H, L, C, e, sig["last"], side, stop, tgt)
                        mir = exit_px(H, L, C, e, sig["last"], -side, fill + side * risk, fill - side * k * risk)
                        rows.append(
                            {
                                "inst": inst,
                                "day": pd.Timestamp(day),
                                "smt": smt,
                                "side": side,
                                "ctx": sig["ctx"],
                                "conf": conf,
                                "tgt": tg,
                                "t": int(d["mm"][e]),
                                "r": ((out - fill) * side - cost) / risk,
                                "gross_r": (out - fill) * side / risk,
                                "r_mirror": ((mir - fill) * -side - cost) / risk,
                            }
                        )
    return rows


def pick(df: pd.DataFrame, ctx: str, conf: str, tg: str) -> pd.DataFrame:
    x = df[(df.conf == conf) & (df.tgt == tg)]
    if ctx == "both":
        x = x[x.ctx == 2]
    elif ctx == "one":
        x = x[x.ctx >= 1]
    return x.sort_values("t").groupby("day", as_index=False).head(1)  # one trade a day: first signal


def evaluate(x: pd.DataFrame, rng, k: int) -> dict[str, Any]:
    yr = pd.DatetimeIndex(x.day).year
    st = stats(x.r.to_numpy())
    row = {
        "all": st,
        "gross_mean": float(x.gross_r.mean()) if len(x) else None,
        "h1": stats(x[yr <= 2023].r.to_numpy()),
        "h2": stats(x[yr >= 2024].r.to_numpy()),
        "by_year": {int(y): float(x[yr == y].r.mean()) for y in sorted(set(yr))},
        "long": stats(x[x.side > 0].r.to_numpy()),
        "short": stats(x[x.side < 0].r.to_numpy()),
        "control_p95": control(x.r.to_numpy(), x.r_mirror.to_numpy(), rng) if len(x) else None,
    }
    alpha = 0.05 / k
    row["pass"] = bool(
        st.get("n", 0) >= 50
        and st["mean_r"] > 0
        and st["p"] < alpha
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
    rng = np.random.default_rng(85)
    yrs = [2022, 2023, 2024, 2025]
    nq, es = ny(load_m1("NSXUSD", yrs)), ny(load_m1("SPXUSD", yrs))
    df = pd.DataFrame(day_trades(nq, es, COSTS["US100"].round_trip, "US100"))
    df_es = pd.DataFrame(day_trades(es, nq, COSTS["US500"].round_trip, "US500"))
    res: dict[str, Any] = {"round": 85}
    smt = df[df.smt]
    grid = {}
    for ctx, conf, tg in itertools.product(CONTEXTS, CONFIRMS, TARGETS):
        key = f"{ctx}|{conf}|{tg}"
        primary = (ctx, conf, tg) == PRIMARY
        grid[key] = evaluate(pick(smt, ctx, conf, tg), rng, 1 if primary else 12)
        grid[key]["primary"] = primary
    res["grid_us100_smt"] = grid
    res["info_no_smt"] = {
        f"{c}|{tg}": evaluate(pick(df[~df.smt], "both", c, tg), rng, 12)["all"] for c in CONFIRMS for tg in TARGETS
    }
    res["info_us500_main"] = {
        f"{c}|{tg}": evaluate(pick(df_es[df_es.smt], "both", c, tg), rng, 12)["all"] for c in CONFIRMS for tg in TARGETS
    }
    res["days_with_smt_sweep"] = int(smt.day.nunique())
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str)[:5000])
