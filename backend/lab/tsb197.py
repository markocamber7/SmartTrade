"""Krug 197: TradingSignalBot TradingView strategies (Pine read, rules ported by hand) on PAXGUSDT / EURUSDT.

PYTHONPATH=. python -m lab.tsb197
Pre-registration: docs/EXPERIMENTS.md, Krug 197.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab.cluster_check import monthly_sum_p
from lab.of193 import minutes

OUT = Path(__file__).parent / "output" / "tsb197.json"
SYMS = {"PAXGUSDT": 0.00025, "EURUSDT": 0.00016}
K = 12
HOLD = 20


def ohlc(m: pd.DataFrame, rule: str) -> pd.DataFrame:
    g = m.resample(rule, label="left", closed="left")
    b = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    return b.dropna().astype(float)


def atr(b: pd.DataFrame, n: int = 14) -> np.ndarray:
    pc = b["close"].shift()
    tr = pd.concat([b["high"] - b["low"], (b["high"] - pc).abs(), (b["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def simulate(b: pd.DataFrame, sigs: list[tuple[int, int, float]], cost: float, tp_r: float) -> list[tuple]:
    o, h, lo, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    out, busy = [], -1
    for t, d, sl in sigs:
        if t <= busy or t >= len(c) - 1:
            continue
        entry = c[t]
        risk = abs(entry - sl)
        if risk <= 0 or (d > 0 and sl >= entry) or (d < 0 and sl <= entry):
            continue
        tp = entry + d * tp_r * risk
        x, k = c[min(t + HOLD, len(c) - 1)], min(t + HOLD, len(c) - 1)
        for j in range(t + 1, min(t + HOLD, len(c) - 1) + 1):
            if (d > 0 and lo[j] <= sl) or (d < 0 and h[j] >= sl):
                x, k = (min(sl, o[j]) if d > 0 else max(sl, o[j])), j
                break
            if (d > 0 and h[j] >= tp) or (d < 0 and lo[j] <= tp):
                x, k = tp, j
                break
        out.append((b.index[t], d * (x - entry) / risk - cost * entry / risk))
        busy = k
    return out


def ny(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return idx.tz_convert("America/New_York")


def s_orb(m):
    b = ohlc(m, "5min")
    t = ny(b.index)
    mins = t.hour * 60 + t.minute
    h, lo, c = b["high"].to_numpy(), b["low"].to_numpy(), b["close"].to_numpy()
    sigs = []
    for _, pos in pd.Series(np.arange(len(b)), index=t.date).groupby(level=0):
        p = pos.to_numpy()
        mm = mins[p]
        rng = p[(mm >= 570) & (mm < 585)]
        if len(rng) != 3:
            continue
        hi, lw = h[rng].max(), lo[rng].min()
        for i in p[(mm >= 585) & (mm < 720)]:
            if c[i] > hi:
                sigs.append((i, 1, lw))
                break
            if c[i] < lw:
                sigs.append((i, -1, hi))
                break
    return b, sigs


def s_london(m):
    b = ohlc(m, "15min")
    t = ny(b.index)
    lon = b.index.tz_convert("Europe/London")
    h, lo, c = b["high"].to_numpy(), b["low"].to_numpy(), b["close"].to_numpy()
    key = (t + pd.Timedelta(hours=5)).date  # trading day starts 19:00 NY
    dr = b.groupby(key).apply(lambda g: g["high"].max() - g["low"].min())
    adr = dr.shift().rolling(14).mean()
    sigs = []
    lmin = lon.hour * 60 + lon.minute
    for d, pos in pd.Series(np.arange(len(b)), index=key).groupby(level=0):
        p = pos.to_numpy()
        lm = lmin[p]
        rng = p[lm < 480]  # the trading day starts 19:00 NY ≈ midnight London, so these are the Asian hours
        if len(rng) < 8 or not np.isfinite(adr.get(d, np.nan)):
            continue
        hi, lw = h[rng].max(), lo[rng].min()
        if hi - lw > 0.6 * adr[d]:
            continue
        for i in p[(lm >= 480) & (lm < 660)]:
            if c[i] > hi:
                sigs.append((i, 1, lw))
                break
            if c[i] < lw:
                sigs.append((i, -1, hi))
                break
    return b, sigs


def s_sweep(m):
    b = ohlc(m, "15min")
    t = ny(b.index)
    mins = t.hour * 60 + t.minute
    h, lo, c = b["high"].to_numpy(), b["low"].to_numpy(), b["close"].to_numpy()
    a = atr(b)
    key = (t + pd.Timedelta(hours=7)).date  # day breaks at 17:00 NY
    days = [(d, pos.to_numpy()) for d, pos in pd.Series(np.arange(len(b)), index=key).groupby(level=0)]
    sigs = []
    for (_, pp), (_, p) in zip(days, days[1:], strict=False):
        pdh, pdl = h[pp].max(), lo[pp].min()
        win = p[(mins[p] >= 180) & (mins[p] < 720)]
        for lvl, d in ((pdh, -1), (pdl, 1)):
            br, ext = None, None
            for i in win:
                beyond = h[i] > lvl if d < 0 else lo[i] < lvl
                if br is None:
                    if beyond:
                        br, ext = i, (h[i] if d < 0 else lo[i])
                else:
                    ext = max(ext, h[i]) if d < 0 else min(ext, lo[i])
                if br is not None:
                    if (d < 0 and c[i] < lvl) or (d > 0 and c[i] > lvl):
                        sigs.append((i, d, ext + 0.1 * a[i] if d < 0 else ext - 0.1 * a[i]))
                        break
                    if i - br + 1 >= 4:
                        break
    sigs.sort()
    return b, sigs


def s_supertrend(m):
    b = ohlc(m, "1h")
    h, lo, c = b["high"].to_numpy(), b["low"].to_numpy(), b["close"].to_numpy()
    a = atr(b, 10)
    up = lw = np.nan
    trend, prev = 1, 0
    sigs = []
    for i in range(1, len(c)):
        if not np.isfinite(a[i]):
            continue
        hl2 = (h[i] + lo[i]) / 2
        bu, bl = hl2 + 3 * a[i], hl2 - 3 * a[i]
        nu = bu if (np.isnan(up) or bu < up or c[i - 1] > up) else up
        nl = bl if (np.isnan(lw) or bl > lw or c[i - 1] < lw) else lw
        if not np.isnan(up):
            trend = (-1 if c[i] < nl else 1) if trend == 1 else (1 if c[i] > nu else -1)
        up, lw = nu, nl
        if prev != 0 and trend != prev:
            sigs.append((i, trend, lw if trend == 1 else up))
        prev = trend
    return b, sigs


def _cross_sigs(b, fast, slow, extra):
    c = b["close"].to_numpy()
    a = atr(b)
    e200 = b["close"].ewm(span=200, adjust=False).mean().to_numpy()
    ll = b["low"].rolling(10).min().to_numpy()
    hh = b["high"].rolling(10).max().to_numpy()
    sigs = []
    for i in range(201, len(c)):
        cu = fast[i] > slow[i] and fast[i - 1] <= slow[i - 1]
        cd = fast[i] < slow[i] and fast[i - 1] >= slow[i - 1]
        if not (cu or cd):
            continue
        d = 1 if cu else -1
        if not extra(i, d) or (d > 0 and c[i] <= e200[i]) or (d < 0 and c[i] >= e200[i]):
            continue
        fd = 0.5 * a[i]
        sl = min(ll[i], c[i] - fd) if d > 0 else max(hh[i], c[i] + fd)
        sigs.append((i, d, sl))
    return sigs


def s_ema(m):
    b = ohlc(m, "15min")
    cl = b["close"]
    f, s = cl.ewm(span=9, adjust=False).mean().to_numpy(), cl.ewm(span=21, adjust=False).mean().to_numpy()
    return b, _cross_sigs(b, f, s, lambda i, d: True)


def s_macd(m):
    b = ohlc(m, "15min")
    cl = b["close"]
    mac = (cl.ewm(span=12, adjust=False).mean() - cl.ewm(span=26, adjust=False).mean()).to_numpy()
    sig = pd.Series(mac).ewm(span=9, adjust=False).mean().to_numpy()
    return b, _cross_sigs(
        b, mac, sig, lambda i, d: (mac[i] < 0 and sig[i] < 0) if d > 0 else (mac[i] > 0 and sig[i] > 0)
    )


def summ(tr, a, b) -> dict:
    sel = [(t, r) for t, r in tr if a <= t < b]
    if len(sel) < 5:
        return {"n": len(sel)}
    r = np.array([x for _, x in sel])
    return {
        "n": len(sel),
        "mean_r": round(float(r.mean()), 3),
        "win": round(float((r > 0).mean()), 3),
        "p_month": round(monthly_sum_p(sel, a, b)["p_month_sum"], 5),
    }


STRATS = {"ORB": s_orb, "LDN": s_london, "SWEEP": s_sweep, "ST": s_supertrend, "EMA": s_ema, "MACD": s_macd}


def main() -> None:
    res = []
    for sym, cost in SYMS.items():
        m = minutes(sym)
        a, z = m.index[0].normalize(), m.index[-1].normalize() + pd.Timedelta(days=1)
        mid = a + (z - a) / 2
        for name, fn in STRATS.items():
            b, sigs = fn(m)
            row = {"strat": name, "sym": sym, "signals": len(sigs)}
            for tp in (1.0, 2.0, 3.0):
                tr = simulate(b, sigs, cost, tp)
                row[f"tp{int(tp)}"] = {"full": summ(tr, a, z), "h1": summ(tr, a, mid), "h2": summ(tr, mid, z)}
            f = row["tp2"]
            row["prolaz"] = bool(
                f["full"].get("n", 0) >= 100
                and f["full"].get("mean_r", -1) > 0
                and f["full"].get("p_month", 1) < 0.05 / K
                and f["h1"].get("mean_r", -1) > 0
                and f["h2"].get("mean_r", -1) > 0
            )
            res.append(row)
            print(
                name,
                sym,
                json.dumps(f["full"]),
                f["h1"].get("mean_r"),
                f["h2"].get("mean_r"),
                row["prolaz"],
                flush=True,
            )
    OUT.write_text(json.dumps(res, indent=1))
    print("TSB197_DONE", sum(r["prolaz"] for r in res), flush=True)


if __name__ == "__main__":
    main()
