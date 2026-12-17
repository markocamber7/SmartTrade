"""Round 84: 8 volume-profile shapes with footprint confirmation (BTC/ETH), the TikTok ORB, and combinations.

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.vp84
"""

# ruff: noqa: SIM300  (upper-case OHLC arrays read as constants)
from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.bias79 import crt
from lab.ict66 import bh
from lab.ict70 import Htf
from lab.orb49 import stats

ROOT = Path(__file__).resolve().parent / "output"
OUT = ROOT / "vp84"
OF = ROOT / "orderflow44"
SYMS = ("BTCUSDT", "ETHUSDT")
NY = "America/New_York"
COST = 0.0018
NB = 60
MIN_RISK = 0.0015
IS_END, VAL_END = pd.Timestamp("2024-07-01"), pd.Timestamp("2025-01-01")
RULES = ("D", "P", "b", "B", "thinI", "flat", "diamond", "excess")
ORBS = (5, 15, 30, 60)
BIASES = ("sma20", "pdclose", "crt_d", "crt_h4", "irl_h4", "irl_d", "qt", "ict_fvg")
FILTERS = ("none", *BIASES, *[f"{a}+{b}" for a, b in itertools.combinations(BIASES, 2)])


# ---------------------------------------------------------------- profile


def load(sym: str) -> pd.DataFrame:
    fs = sorted(OF.glob(f"{sym}_M1_*.pkl"))
    df = pd.concat([pd.read_pickle(f) for f in fs]).sort_index()
    df = df[~df.index.duplicated()]
    df.index = df.index.as_unit("ns")
    return df


def profile(h: np.ndarray, lo: np.ndarray, v: np.ndarray, low: float, high: float) -> np.ndarray:
    w = (high - low) / NB
    a = np.clip(((lo - low) / w).astype(int), 0, NB - 1)
    b = np.clip(((h - low) / w).astype(int), 0, NB - 1)
    per = v / (b - a + 1)
    diff = np.zeros(NB + 1)
    np.add.at(diff, a, per)
    np.add.at(diff, b + 1, -per)
    return np.cumsum(diff)[:NB]


def shape(o: float, h: float, lo: float, c: float, prof: np.ndarray) -> dict[str, Any]:
    rng = h - lo
    w = rng / NB
    tot = prof.sum()
    p = prof / tot
    sm = np.convolve(prof, np.ones(3) / 3, "same")
    ctr = lambda i: lo + (i + 0.5) * w  # noqa: E731
    poc = int(np.argmax(sm))
    pos = (poc + 0.5) / NB
    a = b = poc
    acc = p[poc]
    while acc < 0.7 and (a > 0 or b < NB - 1):
        up = p[b + 1] if b < NB - 1 else -1
        dn = p[a - 1] if a > 0 else -1
        if up >= dn:
            b += 1
            acc += up
        else:
            a -= 1
            acc += dn
    vah, val = lo + (b + 1) * w, lo + a * w
    va_w = (b + 1 - a) / NB
    peaks = [i for i in range(NB) if (i == 0 or sm[i] >= sm[i - 1]) and (i == NB - 1 or sm[i] > sm[i + 1])]
    second = [i for i in peaks if i != poc and sm[i] >= 0.5 * sm[poc] and abs(i - poc) / NB >= 0.25]
    s: dict[str, Any] = {"poc": ctr(poc), "vah": vah, "val": val, "high": h, "low": lo}
    s["D"] = 0.35 <= pos <= 0.65 and not second
    s["P"] = pos >= 0.65 and p[: NB // 2].sum() <= 0.35
    s["b"] = pos <= 0.35 and p[NB // 2 :].sum() <= 0.35
    s["B"] = False
    if second:
        q = max(second, key=lambda i: sm[i])
        i0, i1 = sorted((poc, q))
        k = i0 + int(np.argmin(sm[i0 : i1 + 1]))
        if sm[k] <= 0.5 * min(sm[i0], sm[i1]):
            s.update(B=True, mid=ctr(k), hvn_up=ctr(i1), hvn_dn=ctr(i0))
    s["thinI"] = abs(c - o) >= 0.6 * rng and va_w >= 0.6
    s["trend"] = int(np.sign(c - o))
    third = NB // 3
    if s["trend"] > 0:
        s["micro"] = ctr(NB - third + int(np.argmax(sm[NB - third :])))
    else:
        s["micro"] = ctr(int(np.argmax(sm[:third])))
    s["flat_top"] = p[-6:].sum() >= 0.15
    s["flat_bot"] = p[:6].sum() >= 0.15
    s["diamond"] = 0.4 <= pos <= 0.6 and va_w <= 0.4 and p[-12:].sum() <= 0.10 and p[:12].sum() <= 0.10
    ct = np.cumsum(p[::-1])
    jt = int(np.argmax(ct >= 0.02))
    cb = np.cumsum(p)
    jb = int(np.argmax(cb >= 0.02))
    s["ex_top"], s["base_top"] = jt / NB >= 0.15, lo + (NB - jt) * w
    s["ex_bot"], s["base_bot"] = jb / NB >= 0.15, lo + jb * w
    lb = list(range(int(0.1 * NB), poc))
    la = list(range(poc + 1, int(0.9 * NB)))
    s["lvn_dn"] = ctr(lb[int(np.argmin(sm[lb]))]) if lb else None
    s["lvn_up"] = ctr(la[int(np.argmin(sm[la]))]) if la else None
    return s


# ---------------------------------------------------------------- simulation


def exit_px(h, lo, c, f, last, side, stop, tgt):
    seg = slice(f, last + 1)
    hs = (lo[seg] <= stop) if side > 0 else (h[seg] >= stop)
    ht = (h[seg] >= tgt) if side > 0 else (lo[seg] <= tgt)
    ks = int(np.argmax(hs)) if hs.any() else 10**9
    kt = int(np.argmax(ht)) if ht.any() else 10**9
    if ks == kt == 10**9:
        return c[last]
    return stop if ks <= kt else tgt


def five(df: pd.DataFrame) -> pd.DataFrame:
    b = df.resample("5min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum", "taker_buy": "sum"}
    )
    b = b.dropna(subset=["open"])
    b["dr"] = (2 * b.taker_buy - b.volume) / b.volume.replace(0, np.nan)
    rngb = (b.high - b.low).replace(0, np.nan)
    b["cp"] = (b.close - b.low) / rngb
    b["big"] = b.volume >= 1.5 * b.volume.rolling(288).mean().shift(1)
    return b


def signals(s: dict[str, Any], d: pd.DataFrame, fp: bool) -> list[tuple[str, int, int, float, float | None]]:
    """(rule, bar index in d, side, stop, structural target or None for 2R)."""
    O, H, L, C = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    dr, cp, big = d.dr.fillna(0).to_numpy(), d.cp.fillna(0.5).to_numpy(), d.big.to_numpy(bool)
    tm = d.index.hour * 60 + d.index.minute
    ok = np.asarray(tm <= 21 * 60 + 55)

    def absorb(lv):
        if fp:
            return ok & (L <= lv) & (C > lv) & (dr <= -0.10) & (cp >= 0.5) & big
        return ok & (L <= lv) & (C > lv) & (C > O)

    def trap(lv):
        if fp:
            return ok & (H >= lv) & (C < lv) & (dr >= 0.10) & (cp <= 0.5) & big
        return ok & (H >= lv) & (C < lv) & (C < O)

    def stacked(side):
        if fp:
            return ok & big & ((dr >= 0.25) & (cp >= 0.6) if side > 0 else (dr <= -0.25) & (cp <= 0.4))
        return ok & ((C > O) & (cp >= 0.6) if side > 0 else (C < O) & (cp <= 0.4))

    out: list[tuple[str, int, int, float, float | None]] = []

    def first(rule, m, side, tgt, stop=None):
        idx = np.flatnonzero(m)
        if len(idx):
            i = int(idx[0])
            st = stop(i) if stop else (L[i] if side > 0 else H[i])
            out.append((rule, i, side, st, tgt))

    if s["D"]:
        first("D", absorb(s["val"]), 1, s["poc"])
        first("D", trap(s["vah"]), -1, s["poc"])
    if s["P"] and s["lvn_dn"] is not None:
        first("P", absorb(s["lvn_dn"]), 1, s["high"])
    if s["b"] and s["lvn_up"] is not None:
        first("b", trap(s["lvn_up"]), -1, s["low"])
    if s["B"]:
        first("B", absorb(s["mid"]), 1, s["hvn_up"])
        first("B", trap(s["mid"]), -1, s["hvn_dn"])
    if s["thinI"] and s["trend"]:
        t, lv = s["trend"], s["micro"]
        touch = (L <= lv) & (C > lv) if t > 0 else (H >= lv) & (C < lv)
        first("thinI", touch & stacked(t), t, None)
    if s["flat_top"]:
        first("flat", stacked(1) & (C > s["high"]), 1, None)
    if s["flat_bot"]:
        first("flat", stacked(-1) & (C < s["low"]), -1, None)
    if s["diamond"]:
        for side, lv in ((1, s["vah"]), (-1, s["val"])):
            br = np.flatnonzero(C > lv) if side > 0 else np.flatnonzero(C < lv)
            if len(br):
                m = (absorb(lv) if side > 0 else trap(lv)).copy()
                m[: br[0] + 1] = False
                first("diamond", m, side, None)
    if s["ex_top"]:
        first("excess", trap(s["base_top"]), -1, s["poc"], lambda i: max(s["high"], H[i]))
    if s["ex_bot"]:
        first("excess", absorb(s["base_bot"]), 1, s["poc"], lambda i: min(s["low"], L[i]))
    return out


def vp_trades(sym: str) -> pd.DataFrame:
    m1 = load(sym)
    b5 = five(m1)
    day1 = m1.index.normalize()
    h1, l1, c1 = (m1[k].to_numpy() for k in ("high", "low", "close"))
    t1 = m1.index.asi8
    days = pd.Series(np.arange(len(m1)), index=day1).groupby(level=0)
    bounds = {d: (int(g.iloc[0]), int(g.iloc[-1])) for d, g in days}
    keys = sorted(bounds)
    day5 = b5.index.normalize()
    rows: list[dict[str, Any]] = []
    for prev, cur in zip(keys[:-1], keys[1:], strict=True):
        if cur - prev != pd.Timedelta("1D"):
            continue
        a0, a1 = bounds[prev]
        b0, b1 = bounds[cur]
        if a1 - a0 < 1300 or b1 - b0 < 1300:
            continue
        o, hh, ll, cc = m1.open.iat[a0], h1[a0 : a1 + 1].max(), l1[a0 : a1 + 1].min(), c1[a1]
        if hh <= ll:
            continue
        prof = profile(h1[a0 : a1 + 1], l1[a0 : a1 + 1], m1.volume.to_numpy()[a0 : a1 + 1], ll, hh)
        s = shape(o, hh, ll, cc, prof)
        d = b5[day5 == cur]
        for fp in (True, False):
            for rule, i, side, stop, tgt in signals(s, d, fp):
                t_in = d.index[i] + pd.Timedelta("5min")
                f = int(np.searchsorted(t1, t_in.value))
                if f > b1 or t1[f] != t_in.value:
                    continue
                fill = m1.open.iat[f]
                risk = (fill - stop) * side
                if risk <= 0:
                    continue
                risk = max(risk, MIN_RISK * fill)
                stop = fill - side * risk
                if tgt is None:
                    tgt = fill + side * 2 * risk
                elif (tgt - fill) * side < risk:
                    continue
                k = abs(tgt - fill) / risk
                out = exit_px(h1, l1, c1, f, b1, side, stop, tgt)
                mir = exit_px(h1, l1, c1, f, b1, -side, fill + side * risk, fill - side * k * risk)
                cr = COST * fill / risk
                rows.append(
                    {
                        "sym": sym,
                        "day": cur.tz_localize(None),
                        "rule": rule,
                        "fp": fp,
                        "side": side,
                        "t_in": t_in,
                        "r": (out - fill) * side / risk - cr,
                        "gross_r": (out - fill) * side / risk,
                        "r_mirror": (mir - fill) * -side / risk - cr,
                    }
                )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- ORB (video 2)


def orb_trades(m1: pd.DataFrame, cost: float, inst: str) -> pd.DataFrame:
    loc = m1.tz_convert(NY)
    loc.index = loc.index.as_unit("ns")
    t = loc.index
    mins = np.asarray(t.hour * 60 + t.minute)
    o, h, lo, c = (loc[k].to_numpy() for k in ("open", "high", "low", "close"))
    rows: list[dict[str, Any]] = []
    for d, idx in pd.Series(np.arange(len(t)), index=t.normalize()).groupby(level=0):
        ii = idx.to_numpy()
        mm = mins[ii]
        sess = ii[(mm >= 570) & (mm < 960)]
        if len(sess) < 300 or mm[0] > 570 or not (mm == 570).any():
            continue
        last = sess[-1]
        for L in ORBS:
            orb = ii[(mm >= 570) & (mm < 570 + L)]
            if len(orb) < 0.7 * L:
                continue
            hi, low = h[orb].max(), lo[orb].min()
            if hi <= low:
                continue
            sig = None
            for j in ii[(mm >= 570 + L) & (mm < 930)]:
                up, dn = h[j] > hi, lo[j] < low
                if up and dn:
                    break
                if up or dn:
                    side = 1 if up else -1
                    sig = (j, side, max(o[j], hi) if up else min(o[j], low))
                    break
            if sig is None:
                continue
            j, side, fill = sig
            stop = low if side > 0 else hi
            risk = (fill - stop) * side
            if risk <= 0:
                continue
            out = exit_px(h, lo, c, j, last, side, stop, fill + side * 1e9)
            mir = exit_px(h, lo, c, j, last, -side, fill + side * risk, fill - side * 1e9)
            rows.append(
                {
                    "sym": inst,
                    "day": d.tz_localize(None),
                    "rule": f"orb{L}",
                    "side": side,
                    "t_in": t[j].tz_convert("UTC"),
                    "r": ((out - fill) * side - cost) / risk,
                    "gross_r": (out - fill) * side / risk,
                    "r_mirror": ((mir - fill) * -side - cost) / risk,
                }
            )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- biases


def bias_table(m1: pd.DataFrame, tz: str, t_in: pd.Series, side: np.ndarray) -> pd.DataFrame:
    """Agree flags (bias in trade direction) using only candles closed before t_in."""
    t_in = pd.DatetimeIndex(t_in).tz_convert("UTC").as_unit("ns")
    m1 = m1.copy()
    m1.index = m1.index.as_unit("ns")
    loc = m1[["open", "high", "low", "close"]].tz_convert(tz)
    dd = loc.groupby(loc.index.date).agg({"open": "first", "high": "max", "low": "min", "close": "last"})
    dd.index = pd.DatetimeIndex(dd.index).tz_localize(tz).as_unit("ns")
    do, dh, dl, dc = (dd[k].to_numpy() for k in ("open", "high", "low", "close"))
    tloc = t_in.tz_convert(tz).normalize()
    kd = np.searchsorted(dd.index.asi8, tloc.asi8, side="left") - 1
    ok = kd >= 0
    kd = np.maximum(kd, 0)
    sma = pd.Series(dc).rolling(20).mean().to_numpy()
    out = pd.DataFrame(index=range(len(t_in)))
    out["sma20"] = ok & (np.sign(dc - sma)[kd] == side)
    out["pdclose"] = ok & (np.sign(dc - do)[kd] == side)
    out["crt_d"] = ok & (crt(dh, dl, dc)[kd] == side)
    h4 = (
        m1[["open", "high", "low", "close"]]
        .resample("4h", label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        .dropna()
    )
    c4 = (h4.index + pd.Timedelta("4h")).asi8
    k4 = np.searchsorted(c4, t_in.asi8, side="right") - 1
    crt4 = crt(*(h4[k].to_numpy() for k in ("high", "low", "close")))
    out["crt_h4"] = (k4 >= 0) & (crt4[np.maximum(k4, 0)] == side)
    for name, b, freq in (("irl_h4", h4, "4h"), ("irl_d", dd, "1D")):
        hf = Htf(b, freq)
        k = hf.state_at(t_in.asi8)
        out[name] = (k >= 0) & (hf.bias["marko"][np.maximum(k, 0)] == side)
    out["qt"] = np.asarray(t_in.tz_convert(NY).hour < 12)
    b5 = m1[["high", "low"]].resample("5min", label="left", closed="left").agg({"high": "max", "low": "min"}).dropna()
    hb, lb = b5.high.to_numpy(), b5.low.to_numpy()
    up = np.r_[False, False, lb[2:] > hb[:-2]]
    dn = np.r_[False, False, hb[2:] < lb[:-2]]
    up6 = pd.Series(up).rolling(6, min_periods=1).max().to_numpy() > 0
    dn6 = pd.Series(dn).rolling(6, min_periods=1).max().to_numpy() > 0
    c5 = (b5.index + pd.Timedelta("5min")).asi8
    k5 = np.searchsorted(c5, t_in.asi8, side="right") - 1
    k5c = np.maximum(k5, 0)
    out["ict_fvg"] = (k5 >= 0) & np.where(side > 0, up6[k5c], dn6[k5c])
    return out


# ---------------------------------------------------------------- evaluation


def control(r: np.ndarray, rm: np.ndarray, rng, n: int = 2000) -> float:
    pick = rng.random((n, len(r))) < 0.5
    return float(np.percentile(np.where(pick, r, rm).mean(axis=1), 95))


def control_total(r: np.ndarray, rm: np.ndarray, rng, n: int = 2000) -> float:
    pick = rng.random((n, len(r))) < 0.5
    return float(np.percentile(np.where(pick, r, rm).sum(axis=1), 95))


def period(day: pd.Series, crypto: bool) -> np.ndarray:
    d = pd.DatetimeIndex(day)
    if crypto:
        return np.where(d < IS_END, "train", np.where(d < VAL_END, "val", "test"))
    return np.where(d.year <= 2023, "train", np.where(d.year == 2024, "val", "test"))


def filt(df: pd.DataFrame, name: str) -> pd.DataFrame:
    if name == "none":
        return df
    m = np.ones(len(df), bool)
    for b in name.split("+"):
        m &= df[b].to_numpy(bool)
    return df[m]


def run(fred81: Path | None = None) -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(84)
    res: dict[str, Any] = {"round": 84}
    # ---- A3: volume profile shapes
    parts = []
    for sym in SYMS:
        tr = vp_trades(sym)
        m1 = load(sym)
        bt = bias_table(m1, "UTC", tr.t_in, tr.side.to_numpy())
        parts.append(pd.concat([tr.reset_index(drop=True), bt], axis=1))
    vp = pd.concat(parts, ignore_index=True)
    vp["per"] = period(vp.day, True)
    a3: dict[str, Any] = {}
    for rule in RULES:
        row: dict[str, Any] = {}
        for fp in (True, False):
            g = vp[(vp.rule == rule) & (vp.fp == fp)]
            key = "fp" if fp else "no_fp"
            row[key] = {p: stats(g[g.per == p].r.to_numpy()) for p in ("train", "val", "test")}
            row[key]["all"] = stats(g.r.to_numpy())
            row[key]["gross_all"] = float(g.gross_r.mean()) if len(g) else None
            row[key]["by_side"] = {int(s): stats(g[g.side == s].r.to_numpy()) for s in (1, -1)}
            row[key]["by_sym"] = {s: stats(g[g.sym == s].r.to_numpy()) for s in SYMS}
        g = vp[(vp.rule == rule) & vp.fp & (vp.per == "test")]
        row["control_p95_test"] = control(g.r.to_numpy(), g.r_mirror.to_numpy(), rng) if len(g) else None
        f = row["fp"]
        te = f["test"]
        row["pass"] = bool(
            f["train"].get("n", 0)
            and f["train"]["mean_r"] > 0
            and f["val"].get("n", 0)
            and f["val"]["mean_r"] > 0
            and te.get("n", 0) >= 30
            and te["mean_r"] > 0
            and te["p"] < 0.05 / len(RULES)
            and (te["without_top5"] or -1) > 0
            and te["mean_r"] > (row["control_p95_test"] or 9)
        )
        a3[rule] = row
    res["A3_vp"] = a3
    res["A3_shape_days"] = {
        r: int(vp[(vp.rule == r) & ~vp.fp].day.nunique()) for r in RULES
    }  # days with a no-fp signal, info only
    # ---- A4: ORB video 2
    orbp = []
    for inst, hd in (("US100", "NSXUSD"), ("US500", "SPXUSD")):
        m1 = load_m1(hd, [2022, 2023, 2024, 2025])
        tr = orb_trades(m1, COSTS[inst].round_trip, inst)
        bt = bias_table(m1, NY, tr.t_in, tr.side.to_numpy())
        orbp.append(pd.concat([tr.reset_index(drop=True), bt], axis=1))
    orb = pd.concat(orbp, ignore_index=True)
    orb["per"] = period(orb.day, False)
    a4: dict[str, Any] = {}
    for inst in ("US100", "US500"):
        for L in ORBS:
            g = orb[(orb.sym == inst) & (orb.rule == f"orb{L}")]
            yr = pd.DatetimeIndex(g.day).year
            st = stats(g.r.to_numpy())
            row = {
                "all": st,
                "gross_mean": float(g.gross_r.mean()),
                "h1": stats(g[yr <= 2023].r.to_numpy()),
                "h2": stats(g[yr >= 2024].r.to_numpy()),
                "by_year": {int(y): float(g[yr == y].r.mean()) for y in sorted(set(yr))},
                "control_total_p95": control_total(g.r.to_numpy(), g.r_mirror.to_numpy(), rng),
                "mirror_total": float(g.r_mirror.sum()),
            }
            row["pass"] = bool(
                inst == "US100"
                and st["n"] >= 200
                and st["mean_r"] > 0
                and st["p"] < 0.05 / len(ORBS)
                and row["h1"]["mean_r"] > 0
                and row["h2"]["mean_r"] > 0
                and (st["without_top5"] or -1) > 0
                and st["total_r"] > row["control_total_p95"]
            )
            a4[f"{inst}|orb{L}"] = row
    res["A4_orb"] = a4
    # ---- B: combinations
    bases: list[tuple[str, pd.DataFrame]] = [(f"vp|{r}", vp[(vp.rule == r) & vp.fp]) for r in RULES]
    bases += [(f"{i}|orb{L}", orb[(orb.sym == i) & (orb.rule == f"orb{L}")]) for i in ("US100", "US500") for L in ORBS]
    table = []
    for name, g in bases:
        for fl in FILTERS:
            x = filt(g, fl)
            row = {"base": name, "filter": fl}
            for p in ("train", "val", "test"):
                row[p] = stats(x[x.per == p].r.to_numpy())
            table.append(row)
    k = len(table)
    tr_ok = [i for i, r in enumerate(table) if r["train"].get("n", 0) >= 30 and r["train"]["mean_r"] > 0]
    pv = np.array([r["train"]["p"] if i in tr_ok else 1.0 for i, r in enumerate(table)])
    bh_ok = list(np.flatnonzero(bh(pv, 0.10)))
    val_ok = [
        i
        for i in bh_ok
        if table[i]["val"].get("n", 0) and table[i]["val"]["mean_r"] > 0 and table[i]["val"]["p"] < 0.05
    ]
    passed = []
    for i in val_ok:
        te = table[i]["test"]
        if (
            te.get("n", 0) >= 30
            and te["mean_r"] > 0
            and te["p"] < 0.05 / max(len(val_ok), 1)
            and (te["without_top5"] or -1) > 0
        ):
            passed.append(i)
    top = sorted(tr_ok, key=lambda i: table[i]["train"]["p"])[:15]
    res["B"] = {
        "k": k,
        "train_positive_n30": len(tr_ok),
        "bh_pass": len(bh_ok),
        "val_pass": len(val_ok),
        "test_pass": [table[i] for i in passed],
        "best_train": [table[i] for i in top],
    }
    # ---- C: Kelly (info)
    res["C_kelly"] = kelly(fred81)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    (OUT / "table.json").write_text(json.dumps(table, default=str))
    vp.drop(columns=["t_in"]).to_pickle(OUT / "vp_trades.pkl")
    return res


def kelly(fred81: Path | None) -> dict[str, Any]:
    from lab import rsi81

    out: dict[str, Any] = {}
    if fred81 is None or not (fred81 / "NASDAQ100.csv").exists():
        out["rsi2_ndx"] = "nema podataka"
    else:
        tr = rsi81.trades(rsi81.read(fred81, "NASDAQ100"), 10, False)
        tr = tr[pd.DatetimeIndex(tr.t_in) >= pd.Timestamp("2009-01-01")]
        out["rsi2_ndx"] = _kelly(tr.net.to_numpy())
    rep = ROOT / "survivor51" / "report.json"
    out["crypto_trend_51"] = "nema popisa tradeova" if not rep.exists() else "vidi survivor51 (agregat)"
    return out


def _kelly(r: np.ndarray) -> dict[str, Any]:
    w, lo = r[r > 0], r[r <= 0]
    p = len(w) / len(r)
    b = w.mean() / -lo.mean()
    f = (b * p - (1 - p)) / b
    return {"n": len(r), "p_win": p, "b": float(b), "kelly": float(f), "half": float(f / 2), "quarter": float(f / 4)}


if __name__ == "__main__":
    import sys

    print(json.dumps(run(Path(sys.argv[1]) if len(sys.argv) > 1 else None), indent=1, default=str)[:6000])
