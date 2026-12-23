"""Round 65: ICT opening range gap, midnight opening price and NWOG claims (newsqlguru/ict-index transcripts).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.ict65
"""

from __future__ import annotations

import json
from math import comb
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.ict64 import HD, YEARS, _ny, _trade
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict65"
ALPHA = 0.05 / 3
GAP_MIN = 0.001


def _days(m1: pd.DataFrame) -> list[tuple[Any, pd.DataFrame]]:
    loc = _ny(m1)
    return [(k, g) for k, g in loc.groupby(loc.index.date) if len(g) > 300]


def _arr(d: pd.DataFrame):
    return (
        d.open.to_numpy(),
        d.high.to_numpy(),
        d.low.to_numpy(),
        d.close.to_numpy(),
        (d.index.hour * 60 + d.index.minute).to_numpy(),
    )


def _row(day, inst, model, side, fill, stop, target, h, lo, c, cost, rng) -> list[dict[str, Any]]:
    r, g = _trade(side, fill, stop, target, h, lo, c, cost)
    rs = 1 if rng.random() < 0.5 else -1
    rr, rg = _trade(rs, fill, fill - rs * abs(fill - stop), fill + rs * abs(target - fill), h, lo, c, cost)
    base = {"day": pd.Timestamp(day), "inst": inst, "model": model}
    return [base | {"control": False, "r": r, "gross_r": g}, base | {"control": True, "r": rr, "gross_r": rg}]


def org_models(inst: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> tuple[list, list]:
    rows: list[dict[str, Any]] = []
    magnet: list[dict[str, Any]] = []
    days = _days(m1)
    for n in range(1, len(days)):
        (_, p), (day, d) = days[n - 1], days[n]
        o, h, lo, c, tm = _arr(d)
        po, ph, pl, pc, ptm = _arr(p)
        k_close = np.where(ptm <= 16 * 60 + 14)[0]
        k_open = np.where(tm == 9 * 60 + 30)[0]
        if not len(k_close) or not len(k_open):
            continue
        pclose, i0 = pc[k_close[-1]], int(k_open[0])
        op = o[i0]
        gap = op - pclose
        e16 = int(np.searchsorted(tm, 16 * 60))
        ce = pclose + gap / 2
        if gap != 0:
            seg_h, seg_l = h[i0:e16].max(), lo[i0:e16].min()
            mirror = op + gap / 2
            magnet.append(
                {
                    "day": pd.Timestamp(day),
                    "inst": inst,
                    "real": bool(seg_l <= ce <= seg_h),
                    "mirror": bool(seg_l <= mirror <= seg_h),
                }
            )
        if abs(gap) < GAP_MIN * op:
            continue
        side = -1 if gap > 0 else 1
        e12 = int(np.searchsorted(tm, 12 * 60))
        sl = slice(i0, e12)
        for name, tgt in (("A1_ce", ce), ("A2_full", pclose)):
            dist = abs(tgt - op)
            rows += _row(day, inst, name, side, op, op - side * dist, tgt, h[sl], lo[sl], c[sl], cost, rng)
        # 65B: Judas run beyond max/min(open, midnight open) before 10:00, then M5 close back through the 9:30 open
        k0 = np.where(tm == 0)[0]
        if not len(k0):
            continue
        mo = o[int(k0[0])]
        lvl = max(op, mo) if gap > 0 else min(op, mo)
        i10 = int(np.searchsorted(tm, 600))
        ran = np.where((h[i0:i10] > lvl) if gap > 0 else (lo[i0:i10] < lvl))[0]
        if not len(ran):
            continue
        start = i0 + int(ran[0])
        entry_i = None
        for k in range(start, len(tm)):
            if tm[k] >= 630:
                break
            if tm[k] % 5 == 4 and ((c[k] < op) if gap > 0 else (c[k] > op)) and k + 1 < len(tm):
                entry_i = k + 1
                break
        if entry_i is None or entry_i >= e12:
            continue
        fill = o[entry_i]
        stop = h[i0:entry_i].max() if gap > 0 else lo[i0:entry_i].min()
        if (fill - ce) * side >= 0 or (fill - stop) * side <= 0:
            continue
        sl = slice(entry_i, e12)
        rows += _row(day, inst, "B_judas", side, fill, stop, ce, h[sl], lo[sl], c[sl], cost, rng)
    return rows, magnet


def midnight_open(inst: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    days = _days(m1)
    closes = pd.Series([g.close.iloc[-1] for _, g in days])
    sma = closes.rolling(20).mean().to_numpy()
    for n in range(20, len(days)):
        (_, p), (day, d) = days[n - 1], days[n]
        bias = 1 if closes[n - 1] > sma[n - 1] else -1
        o, h, lo, c, tm = _arr(d)
        k0 = np.where(tm == 0)[0]
        if not len(k0):
            continue
        i0 = int(k0[0])
        mo = o[i0]
        target = p.high.max() if bias > 0 else p.low.min()
        crossed, entry_i = False, None
        for k in range(i0, len(tm)):
            if tm[k] >= 660:
                break
            if not crossed:
                crossed = (lo[k] < mo) if bias > 0 else (h[k] > mo)
            if crossed and tm[k] % 5 == 4 and ((c[k] > mo) if bias > 0 else (c[k] < mo)) and k + 1 < len(tm):
                entry_i = k + 1
                break
        if entry_i is None:
            continue
        fill = o[entry_i]
        stop = lo[i0:entry_i].min() if bias > 0 else h[i0:entry_i].max()
        if (target - fill) * bias <= 0 or (fill - stop) * bias <= 0:
            continue
        e16 = int(np.searchsorted(tm, 960))
        if e16 <= entry_i:
            continue
        sl = slice(entry_i, e16)
        rows += _row(day, inst, "C_midnight", bias, fill, stop, target, h[sl], lo[sl], c[sl], cost, rng)
    return rows


def nwog(inst: str, m1: pd.DataFrame) -> list[dict[str, Any]]:
    loc = _ny(m1)
    idx = loc.index
    gaps = np.where(np.diff(idx.values).astype("timedelta64[s]").astype(np.int64) > 36 * 3600)[0]  # weekends
    out: list[dict[str, Any]] = []
    for g in gaps:
        fri_close, wk_open = loc.close.iloc[g], loc.open.iloc[g + 1]
        if fri_close == wk_open:
            continue
        t0 = idx[g + 1]
        days_to_wed = (2 - t0.dayofweek) % 7
        end = (t0 + pd.Timedelta(days=days_to_wed)).normalize() + pd.Timedelta(hours=16)
        seg = loc.iloc[g + 1 :]
        seg = seg[seg.index <= end]
        if len(seg) < 500:
            continue
        ce = (fri_close + wk_open) / 2
        mirror = wk_open + (wk_open - ce)
        hi, lo = seg.high.max(), seg.low.min()
        out.append({"week": t0, "inst": inst, "real": bool(lo <= ce <= hi), "mirror": bool(lo <= mirror <= hi)})
    return out


def sign_test(df: pd.DataFrame) -> dict[str, Any]:
    a = int((df.real & ~df.mirror).sum())
    b = int((~df.real & df.mirror).sum())
    n = a + b
    p = sum(comb(n, k) for k in range(a, n + 1)) / 2**n if n else 1.0
    return {
        "n": len(df),
        "real_hit": float(df.real.mean()),
        "mirror_hit": float(df.mirror.mean()),
        "only_real": a,
        "only_mirror": b,
        "p": float(p),
        "passes": bool(p < 0.05 and a > b),
    }


def _evaluate(df: pd.DataFrame) -> dict[str, Any]:
    real, ctrl = df[~df.control], df[df.control]
    y = real.day.dt.year
    tr, va, te = (stats(real[m].r.to_numpy()) for m in (y <= 2023, y == 2024, y == 2025))
    ok = bool(
        tr.get("mean_r", -1) > 0
        and va.get("mean_r", -1) > 0
        and te.get("n", 0) >= 100
        and te["mean_r"] > 0
        and te["p"] < ALPHA
        and (te["without_top5"] or -1) > 0
    )
    suspect = bool(te.get("n") and ((te["pf"] or 0) > 2 or te["win"] > 0.7))
    return {
        "train": tr,
        "validation_2024": va,
        "test_2025": te,
        "gross_mean_r_all": float(real.gross_r.mean()) if len(real) else None,
        "random_side_control": stats(ctrl.r.to_numpy()),
        "random_side_gross_mean_r": float(ctrl.gross_r.mean()) if len(ctrl) else None,
        "by_inst_all": {k: stats(g.r.to_numpy()) for k, g in real.groupby("inst")},
        "passes": ok and not suspect,
        "suspect": suspect,
    }


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(65)
    m1s = {k: load_m1(v, YEARS) for k, v in HD.items()}
    rows: list[dict[str, Any]] = []
    mag: list[dict[str, Any]] = []
    for k in ("US100", "US500"):
        r, m = org_models(k, m1s[k], COSTS[k].round_trip, rng)
        rows += r
        mag += m
    for k, m1 in m1s.items():
        rows += midnight_open(k, m1, COSTS[k].round_trip, rng)
    df = pd.DataFrame(rows)
    y = df.day.dt.year
    a1 = stats(df[(df.model == "A1_ce") & ~df.control & (y <= 2023)].r.to_numpy())
    a2 = stats(df[(df.model == "A2_full") & ~df.control & (y <= 2023)].r.to_numpy())
    pick = "A1_ce" if a1["mean_r"] >= a2["mean_r"] else "A2_full"
    res: dict[str, Any] = {"round": 65, "alpha": ALPHA}
    res["A_org_fill"] = {"train_A1": a1, "train_A2": a2, "pick": pick} | _evaluate(df[df.model == pick])
    res["B_org_judas"] = _evaluate(df[df.model == "B_judas"])
    res["C_midnight_open"] = _evaluate(df[df.model == "C_midnight"])
    nw = pd.DataFrame([r for k, m1 in m1s.items() for r in nwog(k, m1)])
    res["D_magnet"] = {"org_ce": sign_test(pd.DataFrame(mag)), "nwog_ce": sign_test(nw)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    df.to_pickle(OUT / "trades.pkl")
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
