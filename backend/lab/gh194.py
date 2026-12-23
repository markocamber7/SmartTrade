"""Krug 194: three public GitHub gold robots, rules ported by hand (their code is only read, never run).

B1 Sunrise Ogle pullback window (M5, long only), B2 FvgGold (M15), B3 GOLD_ORB simplified (H1).
Data: Binance PAXGUSDT 1m from round 193. Pre-registration: docs/EXPERIMENTS.md, Krug 194.

PYTHONPATH=. python -m lab.gh194
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from lab.of193 import minutes

OUT = Path(__file__).parent / "output" / "gh194.json"
COST = 0.00025  # round trip, fraction of price


def ohlc(m: pd.DataFrame, rule: str) -> pd.DataFrame:
    g = m.resample(rule, label="left", closed="left")
    b = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    return b.dropna().astype(float)


def tr(b: pd.DataFrame) -> pd.Series:
    pc = b["close"].shift()
    return pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def trade(t, side, entry, sl, tp, o, h, lo, c, start, stop_at=None, be=None):
    """Walk bars from `start`; SL before TP in one bar; optional break-even (trigger, new_sl); exit at stop_at close."""
    end = len(c) - 1 if stop_at is None else min(stop_at, len(c) - 1)
    for k in range(start, end + 1):
        if side > 0:
            if lo[k] <= sl:
                x = min(sl, o[k]) if k > start else sl
                return k, x
            if h[k] >= tp:
                return k, max(tp, o[k]) if k > start else tp
            if be is not None and h[k] - entry >= be[k] and sl < entry:
                sl = entry + 0.02
        else:
            if h[k] >= sl:
                x = max(sl, o[k]) if k > start else sl
                return k, x
            if lo[k] <= tp:
                return k, min(tp, o[k]) if k > start else tp
            if be is not None and entry - lo[k] >= be[k] and sl > entry:
                sl = entry - 0.02
    return end, c[end]


def rec(idx, t_in, k, side, entry, sl, x, risk=None):
    risk = abs(entry - sl) if risk is None else risk
    gross = side * (x - entry) / risk
    return {"t": str(idx[t_in]), "side": side, "gross": gross, "r": gross - COST * entry / risk, "bars": k - t_in}


def b1_sunrise(m: pd.DataFrame) -> list[dict]:
    b = ohlc(m, "5min")
    o, h, lo, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    cl = b["close"]
    e14, e24, e100 = ema(cl, 14).to_numpy(), ema(cl, 24).to_numpy(), ema(cl, 100).to_numpy()
    atr = tr(b).ewm(alpha=1 / 10, adjust=False).mean().to_numpy()
    out, state, t, n = [], "scan", 1, len(c)
    sig_atr = cnt = top = bot = exp = 0
    while t < n - 1:
        if state == "scan":
            cross = (c[t] > e14[t] and c[t - 1] <= e14[t - 1]) or (c[t] > e24[t] and c[t - 1] <= e24[t - 1])
            if cross and c[t] > e100[t] and atr[t] <= 2.0:
                state, sig_atr, cnt = "armed", atr[t], 0
        elif state == "armed":
            if c[t] < o[t]:
                cnt += 1
                if cnt >= 3:
                    chg = atr[t] - sig_atr
                    if chg > 0 and not (0.2 <= chg <= 1.6):
                        state = "scan"
                    else:
                        off = 0.001 * (h[t] - lo[t])
                        top, bot, exp, state = h[t] + off, lo[t] - off, t + 1, "window"
            else:
                state = "scan"
        elif state == "window":
            if t > exp:
                state, cnt = "armed", 0
            elif h[t] >= top:
                e = t + 1
                entry = o[e]
                sl, tp = entry - 4.5 * atr[t], entry + 6.5 * atr[t]
                k, x = trade(t, 1, entry, sl, tp, o, h, lo, c, e)
                out.append(rec(b.index, e, k, 1, entry, sl, x))
                state, t = "scan", k + 1
                continue
            elif lo[t] <= bot:
                state, cnt = "armed", 0
        t += 1
    return out


def b2_fvg(m: pd.DataFrame, expire: bool = False) -> list[dict]:
    b = ohlc(m, "15min")
    o, h, lo, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    idx = b.index
    atr = tr(b).rolling(14).mean().to_numpy()
    h1 = ohlc(m, "1h")
    f50, f200 = ema(h1["close"], 50), ema(h1["close"], 200)
    # H1 values known at the M15 bar close: use the last completed H1 bar
    shift = pd.Timedelta("1h") - pd.Timedelta("15min")
    hf = f50.reindex(idx - shift, method="ffill").to_numpy()
    hf_prev = f50.shift().reindex(idx - shift, method="ffill").to_numpy()
    hs_prev = f200.shift().reindex(idx - shift, method="ffill").to_numpy()
    # inside the forming hour MT5 uses the live H1 EMA; the previous completed H1 is a close, honest proxy
    bias = np.where(hf_prev > hs_prev, 1, np.where(hf_prev < hs_prev, -1, 0))
    ema50 = hf
    hour = idx.hour
    kz = ((hour >= 7) & (hour < 10)) | ((hour >= 12) & (hour < 21))
    # order blocks: impulse body ≥ 1.5 ATR, opposite prior candle, size ≥ 0.10 $
    obs: list[list] = []  # [type, top, bot, t1]
    zones: list[dict] = []
    seen: set[int] = set()
    out = []
    pend = None  # dict(side, entry, sl, tp, t_place)
    pos_until = -1
    n = len(c)
    for t in range(3, n - 1):
        # at close of bar t (MT5 index 1 = bar t, index i = bar t-i+1)
        # pending fill on bar t
        if pend is not None and t > pend["t_place"] and t > pos_until:
            fill = lo[t] <= pend["entry"] if pend["side"] > 0 else h[t] >= pend["entry"]
            if fill:
                entry = min(pend["entry"], o[t]) if pend["side"] > 0 else max(pend["entry"], o[t])
                k, x = trade(t, pend["side"], entry, pend["sl"], pend["tp"], o, h, lo, c, t, be=0.5 * atr)
                out.append(rec(idx, t, k, pend["side"], entry, pend["sl"], x, risk=abs(pend["entry"] - pend["sl"])))
                pos_until, pend = k, None
        if not np.isfinite(atr[t]):
            continue
        # order blocks (impulse bar j, prior bar j-1), within 50 bars
        j = t - 1
        if j >= 1:
            body = abs(c[j] - o[j])
            if body >= 1.5 * atr[t]:
                if c[j] > o[j] and c[j - 1] < o[j - 1]:
                    typ = 1
                elif c[j] < o[j] and c[j - 1] > o[j - 1]:
                    typ = -1
                else:
                    typ = 0
                top_, bot_ = max(o[j - 1], c[j - 1]), min(o[j - 1], c[j - 1])
                if typ and top_ - bot_ >= 0.10:
                    obs.append([typ, top_, bot_, j - 1])
        obs = [z for z in obs if z[3] >= t - 50 and not ((z[0] == 1 and c[t] < z[2]) or (z[0] == -1 and c[t] > z[1]))]
        # FVGs: candles a=i, mid=i-1, b=i-2 in MT5 terms -> bars s-2, s-1, s with age(mid) 2..20
        for age in range(2, 21):
            mid = t - age + 1
            a, bb = mid - 1, mid + 1
            if a < 0 or bb > t or mid in seen:
                continue
            if lo[bb] > h[a]:
                typ, gt, gb = 1, lo[bb], h[a]
            elif h[bb] < lo[a]:
                typ, gt, gb = -1, lo[a], h[bb]
            else:
                continue
            if gt - gb < 0.25:
                continue
            rng = h[mid] - lo[mid]
            disp = abs(c[mid] - o[mid]) / rng if rng > 0 else 0
            score = min((gt - gb) / atr[t], 1.0) * 30 + disp * 30
            score += 20 if typ == bias[t] else 0
            score += (1 - age / 20) * 10
            if np.isfinite(ema50[t]) and ((typ == 1 and c[t] < ema50[t]) or (typ == -1 and c[t] > ema50[t])):
                score += 10
            for z in obs:
                if z[0] != typ:
                    continue
                if gt >= z[2] and gb <= z[1]:
                    score += 20
                    break
                d = gb - z[1] if typ == 1 else z[2] - gt
                if 0 <= d <= 2.0:
                    score += 20
                    break
            if score < 50:
                continue
            seen.add(mid)
            zones.append({"type": typ, "top": gt, "bot": gb, "mid_px": (gt + gb) / 2, "t1": mid, "placed": False})
        zones = [
            z
            for z in zones
            if z["t1"] >= t - 20
            and not ((z["type"] == 1 and c[t] < z["mid_px"]) or (z["type"] == -1 and c[t] > z["mid_px"]))
        ]
        if expire and pend is not None and pend["zone"] not in zones:
            pend = None
        if bias[t] == 0 or not kz[t] or pend is not None or t <= pos_until:
            continue
        for z in zones:
            if z["placed"] or z["type"] != bias[t]:
                continue
            if z["type"] == 1:
                entry, sl = z["bot"] + 1.5, z["bot"] - 3.0
                if c[t] - entry < 0.3:
                    continue
                tp = entry + 1.5 * (entry - sl)
            else:
                entry, sl = z["top"] - 1.5, z["top"] + 3.0
                if entry - c[t] < 0.3:
                    continue
                tp = entry - 1.5 * (sl - entry)
            z["placed"] = True
            pend = {"side": z["type"], "entry": entry, "sl": sl, "tp": tp, "t_place": t, "zone": z}
            break
    return out


def b3_orb(m: pd.DataFrame) -> list[dict]:
    b = ohlc(m, "1h")
    o, h, lo, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    day = (b.index + pd.Timedelta("1h")).normalize()
    out = []
    for _, pos in pd.Series(np.arange(len(b)), index=day).groupby(level=0):
        p = pos.to_numpy()
        if len(p) < 6:
            continue
        hi, lw = h[p[:3]].max(), lo[p[:3]].min()
        trades, i = 0, 3
        last = p[-1]
        while i < len(p) - 1 and trades < 2:
            t = p[i]
            side = 1 if c[t] > hi else -1 if c[t] < lw else 0
            if side:
                e = t + 1
                entry = o[e]
                sl, tp = entry - side * 4.0, entry + side * 12.0
                k, x = trade(t, side, entry, sl, tp, o, h, lo, c, e, stop_at=last)
                out.append(rec(b.index, e, k, side, entry, sl, x))
                trades += 1
                i = int(np.searchsorted(p, k)) + 1
                continue
            i += 1
    return out


def summ(tr_: list[dict], lo_: str, hi_: str) -> dict:
    r = np.array([x["r"] for x in tr_ if lo_ <= x["t"][:10] <= hi_])
    g = np.array([x["gross"] for x in tr_ if lo_ <= x["t"][:10] <= hi_])
    if len(r) < 2:
        return {"n": int(len(r))}
    z = r.mean() / (r.std(ddof=1) / math.sqrt(len(r))) if r.std(ddof=1) > 0 else 0.0
    p = 0.5 * math.erfc(z / math.sqrt(2))
    w = r[r > 0].sum()
    lsum = -r[r < 0].sum()
    return {
        "n": int(len(r)),
        "mean_r": round(float(r.mean()), 3),
        "mean_gross": round(float(g.mean()), 3),
        "win": round(float((r > 0).mean()), 3),
        "pf": round(float(w / lsum), 2) if lsum > 0 else None,
        "p": round(p, 4),
    }


OOS = {
    "B1": [("2025-08-01", "2026-11-30")],
    "B2": [("2020-09-01", "2025-12-31"), ("2026-08-01", "2026-11-30")],
    "B3": [("2023-01-01", "2026-11-30")],
}


def verdict(name: str, trades: list[dict]) -> dict:
    sel = [x for x in trades if any(a <= x["t"][:10] <= b for a, b in OOS[name])]
    ts = sorted(x["t"] for x in sel)
    oos = summ(sel, "0000", "9999")
    halves = []
    if len(ts) >= 4:
        mid = ts[len(ts) // 2]
        halves = [
            summ([x for x in sel if x["t"] < mid], "0000", "9999"),
            summ([x for x in sel if x["t"] >= mid], "0000", "9999"),
        ]
    years = {y: summ(trades, f"{y}-01-01", f"{y}-12-31") for y in range(2020, 2027)}
    ok = (
        oos.get("n", 0) >= 30
        and oos.get("mean_r", -1) > 0
        and oos.get("p", 1) < 0.05 / 3
        and len(halves) == 2
        and all(hh.get("mean_r", -1) > 0 for hh in halves)
    )
    return {"oos": oos, "halves": halves, "full": summ(trades, "0000", "9999"), "years": years, "prolaz": bool(ok)}


def main() -> None:
    m = minutes("PAXGUSDT")
    res = {}
    for name, fn in (("B1", b1_sunrise), ("B2", b2_fvg), ("B3", b3_orb)):
        tl = fn(m)
        res[name] = verdict(name, tl)
        print(name, json.dumps({k: res[name][k] for k in ("oos", "halves", "full", "prolaz")}), flush=True)
    x = b2_fvg(m, expire=True)  # informative: pending order expires with its FVG (not the EA's literal behaviour)
    res["B2x_info"] = verdict("B2", x)
    print("B2x_info", json.dumps(res["B2x_info"]["full"]), flush=True)
    OUT.write_text(json.dumps(res, indent=1))
    print("GH194_DONE", flush=True)


if __name__ == "__main__":
    main()
