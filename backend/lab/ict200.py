"""Krug 200: ICT zoo (round 66 signals) with a corrected 1-minute simulator and the user's money management.

Exits: A fixed 2R; B 50 % at 2R, rest to the liquidity target (≥ 2R beyond, else 4R) with break-even after 2R;
B0 like B without break-even (informative). 1 % risk per trade for the equity figures.

PYTHONPATH=. python -m lab.ict200
Pre-registration: docs/EXPERIMENTS.md, Krug 200.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import ict66
from lab.of193 import minutes

OUT = Path(__file__).parent / "output" / "ict200.json"
SYMS = {"PAXGUSDT": 0.00025, "EURUSDT": 0.00016}
EXITS = ("A", "B", "B0")


class Min:
    def __init__(self, m1: pd.DataFrame, bars_idx: pd.DatetimeIndex):
        loc = m1.index.tz_convert(ict66.NY)
        self.o, self.h, self.l, self.c = (m1[k].to_numpy(float) for k in ("open", "high", "low", "close"))
        self.t = loc
        self.tm = (loc.hour * 60 + loc.minute).to_numpy()
        self.bar_pos = loc.searchsorted(bars_idx)  # first minute of each M5 bar


def first_hit(h, low, side, sl, tp, k0_far_only: bool, approach: int):
    """Index of first minute (relative) where SL or TP is hit; returns (idx, 'sl'|'tp'|None).
    In minute 0 of a limit fill only levels beyond the fill in the approach direction count."""
    hs = (low <= sl) if side > 0 else (h >= sl)
    ht = (h >= tp) if side > 0 else (low <= tp)
    if k0_far_only and len(hs):
        # approach = direction price moved to reach the fill (-1 down for a buy limit, +1 up for a sell limit);
        # inside the fill minute only levels further along that direction are surely after the fill
        below_counts = approach < 0
        sl_below, tp_below = side > 0, side < 0
        hs[0] = hs[0] and (sl_below == below_counts)
        ht[0] = ht[0] and (tp_below == below_counts)
    ks = int(np.argmax(hs)) if hs.any() else 10**9
    kt = int(np.argmax(ht)) if ht.any() else 10**9
    if ks == 10**9 and kt == 10**9:
        return None, None
    return (ks, "sl") if ks <= kt else (kt, "tp")


def simulate(mm: Min, m: ict66.Mkt, sig: dict, side: int, stop_dist: float, liq: float, cost: float, forced=None):
    i = sig["i"]
    d = m.day_id[i]
    end_bar = m.day_end[d]
    lim_end = min(end_bar, i + 1 + ict66.EXPIRY)
    if sig["entry"] == "sb":
        while lim_end > i + 1 and m.tm[lim_end - 1] >= sig["sb_end"]:
            lim_end -= 1
    px = sig["px"]
    a = mm.bar_pos[i + 1] if i + 1 < len(mm.bar_pos) else len(mm.o)
    b_end = mm.bar_pos[end_bar] if end_bar < len(mm.bar_pos) else len(mm.o)
    if forced is not None:
        k, fill, limit = forced
    elif sig["limit"]:
        z = mm.bar_pos[lim_end] if lim_end < len(mm.bar_pos) else len(mm.o)
        if z <= a:
            return None
        touch = (mm.l[a:z] <= px) if sig["side"] > 0 else (mm.h[a:z] >= px)
        if not touch.any():
            return None
        k = a + int(np.argmax(touch))
        fill = min(mm.o[k], px) if sig["side"] > 0 else max(mm.o[k], px)
        limit = mm.o[k] != fill  # filled inside the minute (not at its open)
    else:
        k = a
        if k >= b_end:
            return None
        fill, limit = mm.o[k], False
    # exit at 16:00 NY of the signal day
    seg_t = mm.tm[k:b_end]
    ex = k + int(np.searchsorted(seg_t, ict66.EXIT_MIN)) if len(seg_t) else k
    if ex <= k:
        return None
    if stop_dist is None:
        stop_dist = max(abs(fill - sig["stop"]), 0.5 * m.atr[i])  # minimum stop 0.5 ATR(14, M5)
    if stop_dist <= 0:
        return None
    approach = -1 if sig["side"] > 0 else 1
    h, low = mm.h[k:ex], mm.l[k:ex]
    sl = fill - side * stop_dist
    t1 = fill + side * 2 * stop_dist
    cost_r = cost * fill / stop_dist
    out: dict[str, float] = {}
    # A: fixed 2R
    j, what = first_hit(h, low, side, sl, t1, limit, approach)
    ra = (-1.0 if what == "sl" else 2.0) if what else side * (mm.c[ex - 1] - fill) / stop_dist
    out["A"] = ra - cost_r
    # B / B0: half at 2R, rest to liq (>= 2R beyond 2R) else 4R
    t2 = liq if (not np.isnan(liq) and (liq - t1) * side >= 2 * stop_dist) else fill + side * 4 * stop_dist
    r2 = side * (t2 - fill) / stop_dist
    for name, be in (("B", True), ("B0", False)):
        if what != "tp":
            out[name] = out["A"]
            continue
        rest_h, rest_l = h[j + 1 :], low[j + 1 :]
        sl2 = fill if be else sl
        j2, w2 = first_hit(rest_h, rest_l, side, sl2, t2, False, approach)
        if w2 == "tp":
            rr = r2
        elif w2 == "sl":
            rr = 0.0 if be else -1.0
        else:
            rr = side * (mm.c[ex - 1] - fill) / stop_dist
        out[name] = 0.5 * 2.0 + 0.5 * rr - cost_r
    return out, (k, fill, limit), stop_dist


def market(sym: str, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    m1 = minutes(sym)
    b = ict66.m5_bars(m1)
    m = ict66.Mkt(b)
    pc = b["close"].shift()
    tr = pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)
    m.atr = tr.ewm(alpha=1 / 14, adjust=False).mean().to_numpy()
    mm = Min(m1, b.index)
    sigs = ict66._signals(m)
    sh_hist, sl_hist = np.where(m.sh)[0] + 2, np.where(m.sl)[0] + 2
    sh_idx, sl_idx = np.where(m.sh)[0], np.where(m.sl)[0]
    rows: list[dict[str, Any]] = []
    for s in sigs:
        i, side = s["i"], s["side"]
        risk = abs(s["px"] - s["stop"])
        if risk <= 0 or i + 1 >= len(m.o):
            continue
        liq = ict66._liq_target(m, i, side, s["px"], risk, sh_idx[sh_hist <= i], sl_idx[sl_hist <= i])
        res = simulate(mm, m, s, side, None, liq, cost)
        if res is None:
            continue
        out, forced, dist = res
        rs = 1 if rng.random() < 0.5 else -1
        ctrl = simulate(mm, m, s, rs, dist, np.nan, cost, forced=forced)
        rows.append(
            {
                "inst": sym,
                "day": pd.Timestamp(m.days[m.day_id[i]]),
                "t_sig": int(m.tm[i]),
                "fill_i": forced[0],
                "entry": s["entry"],
                "bias_ok_sma": bool(m.bias[i] == side),
                "bias_ok_mid": bool(not np.isnan(m.mo[i]) and (forced[1] - m.mo[i]) * side < 0),
                **{f"r_{e}": out[e] for e in EXITS},
                "ctrl": ctrl[0]["A"] if ctrl else np.nan,
            }
        )
    return pd.DataFrame(rows)


def configs() -> list[tuple[str, str, str]]:
    out = [(e, s, b) for e in ict66.ENTRIES for s in ict66.SESSIONS for b in ict66.BIASES]
    return out + [("sb", "sb", b) for b in ict66.BIASES]


def select(df: pd.DataFrame, cfg: tuple[str, str, str]) -> pd.DataFrame:
    e, s, b = cfg
    x = df[df.entry == e]
    if s != "sb":
        lo, hi = ict66.SESSIONS[s]
        x = x[(x.t_sig >= lo) & (x.t_sig < hi)]
    if b == "sma20":
        x = x[x.bias_ok_sma]
    elif b == "midnight":
        x = x[x.bias_ok_mid]
    return x.sort_values("fill_i").drop_duplicates(["inst", "day"], keep="first")


def pstat(r: np.ndarray) -> dict[str, Any]:
    n = len(r)
    if n < 2:
        return {"n": n}
    sd = r.std(ddof=1)
    z = r.mean() / (sd / math.sqrt(n)) if sd > 0 else 0.0
    srt = np.sort(r)
    w, lsum = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": n,
        "mean_r": round(float(r.mean()), 4),
        "p": round(0.5 * math.erfc(z / math.sqrt(2)), 6),
        "win": round(float((r > 0).mean()), 3),
        "pf": round(float(w / lsum), 2) if lsum > 0 else None,
        "without_top5": round(float(srt[:-5].mean()), 4) if n > 5 else None,
    }


def equity(x: pd.DataFrame, col: str, years: float) -> dict[str, float]:
    r = x.sort_values("day")[col].to_numpy()
    eq = np.cumprod(1 + 0.01 * r)
    if not len(eq):
        return {}
    peak = np.maximum.accumulate(eq)
    return {
        "ann_pct": round(float((eq[-1] ** (1 / years) - 1) * 100), 2),
        "max_dd_pct": round(float(((eq - peak) / peak).min() * 100), 2),
    }


def main() -> None:
    rng = np.random.default_rng(200)
    df = pd.concat([market(s, c, rng) for s, c in SYMS.items()], ignore_index=True)
    df.to_pickle(OUT.with_suffix(".pkl"))
    tr_m = df.day < "2024-01-01"
    va_m = (df.day >= "2024-01-01") & (df.day < "2025-01-01")
    te_m = df.day >= "2025-01-01"
    table = []
    for cfg in configs():
        x = select(df, cfg)
        for ex in ("A", "B"):
            col = f"r_{ex}"
            table.append({"cfg": "|".join(cfg), "exit": ex, "train": pstat(x[tr_m.loc[x.index]][col].to_numpy())})
    p = np.array(
        [t["train"].get("p", 1) if t["train"].get("n", 0) >= 100 and t["train"]["mean_r"] > 0 else 1.0 for t in table]
    )
    ok = ict66.bh(p, 0.10)
    surv = []
    for t, flag, pv in zip(table, ok, p, strict=True):
        t["train_bh"] = bool(flag and pv < 1)
        if t["train_bh"]:
            x = select(df, tuple(t["cfg"].split("|")))
            va = pstat(x[va_m.loc[x.index]][f"r_{t['exit']}"].to_numpy())
            t["val_2024"] = va
            if va.get("mean_r", -1) > 0 and va.get("p", 1) < 0.05:
                surv.append(t)
    k = max(len(surv), 1)
    for t in surv:
        x = select(df, tuple(t["cfg"].split("|")))
        xt = x[te_m.loc[x.index]]
        te = pstat(xt[f"r_{t['exit']}"].to_numpy())
        t["test"] = te
        t["test_ctrl"] = float(xt.ctrl.mean())
        t["test_equity_1pct"] = equity(xt, f"r_{t['exit']}", 23 / 12)
        suspect = bool(te.get("n") and ((te.get("pf") or 0) > 2 or te["win"] > 0.7))
        t["prolaz"] = bool(
            te.get("n", 0) >= 100
            and te["mean_r"] > 0
            and te["p"] < 0.05 / k
            and (te["without_top5"] or -1) > 0
            and te["mean_r"] > t["test_ctrl"]
            and not suspect
        )
    # informative: A vs B vs B0 over everything, per entry, full period, and equity at 1 % risk
    yrs = (df.day.max() - df.day.min()).days / 365.25
    info = {}
    for e in (*ict66.ENTRIES, "sb"):
        x = select(df, (e, "all" if e != "sb" else "sb", "none"))
        info[e] = {ex: {**pstat(x[f"r_{ex}"].to_numpy()), **equity(x, f"r_{ex}", yrs)} for ex in EXITS}
        info[e]["ctrl_A"] = round(float(x.ctrl.mean()), 4)
    res = {
        "round": 200,
        "n_configs": len(table),
        "train_bh": int(sum(t["train_bh"] for t in table)),
        "val_survivors": len(surv),
        "passes": [f"{t['cfg']}|{t['exit']}" for t in surv if t.get("prolaz")],
        "survivors": surv,
        "by_entry_all_session": info,
        "top_train": sorted(
            table, key=lambda t: t["train"].get("mean_r", -9) if t["train"].get("n", 0) >= 100 else -9, reverse=True
        )[:10],
    }
    OUT.write_text(json.dumps(res, indent=1, default=str))
    for e, v in info.items():
        print(
            e,
            {ex: (v[ex].get("mean_r"), v[ex].get("ann_pct"), v[ex].get("max_dd_pct")) for ex in EXITS},
            "ctrl",
            v["ctrl_A"],
            flush=True,
        )
    print("ICT200_DONE train_bh", res["train_bh"], "val", len(surv), "passes", res["passes"], flush=True)


if __name__ == "__main__":
    main()
