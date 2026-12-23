"""Order flow and footprint (Binance taker data; FX from HistData has no volume, so no order flow there).

Bar level (Binance M5 klines carry taker-buy volume):
  delta = buy - sell = 2·buy_volume - volume; CVD = cumulative delta;
  delta_z = delta standardised by the previous 288 bars (shift 1, causal).
Pre-registered rules (docs/EXPERIMENTS.md, Krug 25), each holding 12 bars:
  nastavak   |delta_z| > 2                               -> trade in the delta direction
  apsorpcija |delta_z| > 2 and |bar return| < 0.25·ATR14  -> trade against the delta
  cvd_div    48-bar price high (low) without a CVD high (low) -> short (long)
Footprint (trade level, aggTrades): volume per price bucket split into bid (seller-initiated) and ask
(buyer-initiated), delta, POC, value area (70 %), diagonal imbalances >= 300 %.
"""

from __future__ import annotations

import math

import numpy as np

HOLD = 12
Z_WIN = 288


def bar_delta(volume: np.ndarray, buy: np.ndarray) -> np.ndarray:
    return 2 * np.asarray(buy, float) - np.asarray(volume, float)


def rolling_z(x: np.ndarray, win: int = Z_WIN) -> np.ndarray:
    """z of x[t] against x[t-win..t-1] (excludes the current bar)."""
    x = np.asarray(x, float)
    n = len(x)
    out = np.full(n, np.nan)
    if n <= win:
        return out
    c1 = np.concatenate([[0.0], np.cumsum(x)])
    c2 = np.concatenate([[0.0], np.cumsum(x * x)])
    idx = np.arange(win, n)
    s1 = c1[idx] - c1[idx - win]
    s2 = c2[idx] - c2[idx - win]
    mean = s1 / win
    var = np.maximum(s2 / win - mean**2, 0) * win / (win - 1)
    sd = np.sqrt(var)
    out[idx] = np.where(sd > 0, (x[idx] - mean) / np.where(sd > 0, sd, 1), 0.0)
    return out


def atr(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - lo, np.maximum(abs(h - pc), abs(lo - pc)))
    out = np.full(len(tr), np.nan)
    k = np.convolve(tr, np.ones(n) / n, mode="valid")
    out[n - 1 :] = k
    return out


def signals(
    o: np.ndarray, h: np.ndarray, lo: np.ndarray, c: np.ndarray, vol: np.ndarray, buy: np.ndarray
) -> dict[str, list[tuple[int, int]]]:
    """(bar index, direction) per rule; decided at close of bar i (log prices), entered at that close."""
    d = bar_delta(vol, buy)
    z = rolling_z(d)
    a = atr(h, lo, c)
    cvd = np.cumsum(d)
    out: dict[str, list[tuple[int, int]]] = {"nastavak": [], "apsorpcija": [], "cvd_div": []}
    last = {k: -HOLD for k in out}
    for i in range(Z_WIN, len(c) - 1):
        if not np.isfinite(z[i]):
            continue
        if abs(z[i]) > 2 and i - last["nastavak"] >= HOLD:
            out["nastavak"].append((i, 1 if z[i] > 0 else -1))
            last["nastavak"] = i
        if abs(z[i]) > 2 and np.isfinite(a[i]) and abs(c[i] - o[i]) < 0.25 * a[i] and i - last["apsorpcija"] >= HOLD:
            out["apsorpcija"].append((i, -1 if z[i] > 0 else 1))
            last["apsorpcija"] = i
        if i >= 48 and i - last["cvd_div"] >= HOLD:
            w = slice(i - 47, i)  # previous 47 bars
            if h[i] > h[w].max() and cvd[i] <= cvd[w].max():
                out["cvd_div"].append((i, -1))
                last["cvd_div"] = i
            elif lo[i] < lo[w].min() and cvd[i] >= cvd[w].min():
                out["cvd_div"].append((i, 1))
                last["cvd_div"] = i
    return out


def trade_returns(c: np.ndarray, sigs: list[tuple[int, int]], cost: float) -> np.ndarray:
    """Log returns after costs for fixed 12-bar holds (c = log close)."""
    r = [d * (c[i + HOLD] - c[i]) - cost for i, d in sigs if i + HOLD < len(c)]
    return np.asarray(r, float)


# ------------------------------------------------------------------ footprint
def footprint(trades: list[dict], bar_seconds: int = 300, tick: float | None = None, max_rows: int = 40) -> dict:
    """trades: Binance aggTrades rows {p, q, T (ms), m (buyer is maker => seller-initiated)}."""
    if not trades:
        return {"bars": [], "tick": tick}
    prices = np.array([float(t["p"]) for t in trades])
    if tick is None:
        span = float(prices.max() - prices.min()) or float(prices.mean()) * 1e-4
        raw = span / max_rows
        mag = 10 ** math.floor(math.log10(raw))
        tick = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    bars: dict[int, dict] = {}
    for t in trades:
        ts = int(t["T"]) // 1000 // bar_seconds * bar_seconds
        p, q = float(t["p"]), float(t["q"])
        b = bars.setdefault(ts, {"t": ts, "o": p, "h": p, "l": p, "c": p, "levels": {}})
        b["h"], b["l"], b["c"] = max(b["h"], p), min(b["l"], p), p
        lvl = round(math.floor(p / tick) * tick, 10)
        cell = b["levels"].setdefault(lvl, [0.0, 0.0])  # [bid (sell aggressor), ask (buy aggressor)]
        cell[0 if t["m"] else 1] += q
    out = []
    for ts in sorted(bars):
        b = bars[ts]
        lv = sorted(b["levels"].items(), key=lambda kv: -kv[0])
        rows = [{"price": p, "bid": round(v[0], 6), "ask": round(v[1], 6)} for p, v in lv]
        tot = [r["bid"] + r["ask"] for r in rows]
        poc = rows[int(np.argmax(tot))]["price"] if rows else None
        # diagonal imbalance: ask at price p vs bid one level below (buyers lifting), and vice versa
        for k, r in enumerate(rows):
            below = rows[k + 1] if k + 1 < len(rows) else None
            above = rows[k - 1] if k > 0 else None
            r["buy_imb"] = bool(below and below["bid"] > 0 and r["ask"] >= 3 * below["bid"])
            r["sell_imb"] = bool(above and above["ask"] > 0 and r["bid"] >= 3 * above["ask"])
        delta = sum(r["ask"] - r["bid"] for r in rows)
        out.append(
            {
                "t": ts,
                "o": b["o"],
                "h": b["h"],
                "l": b["l"],
                "c": b["c"],
                "rows": rows,
                "poc": poc,
                "delta": round(delta, 6),
                "volume": round(sum(tot), 6),
            }
        )
    cvd = 0.0
    for b in out:
        cvd += b["delta"]
        b["cvd"] = round(cvd, 6)
    return {"bars": out, "tick": tick, "profile": volume_profile(out)}


def volume_profile(bars: list[dict], area: float = 0.7) -> dict:
    vol: dict[float, float] = {}
    for b in bars:
        for r in b["rows"]:
            vol[r["price"]] = vol.get(r["price"], 0.0) + r["bid"] + r["ask"]
    if not vol:
        return {}
    levels = sorted(vol)
    v = np.array([vol[p] for p in levels])
    i = int(np.argmax(v))
    lo = hi = i
    acc, total = v[i], v.sum()
    while acc < area * total and (lo > 0 or hi < len(v) - 1):
        up = v[hi + 1] if hi < len(v) - 1 else -1
        dn = v[lo - 1] if lo > 0 else -1
        if up >= dn:
            hi += 1
            acc += up
        else:
            lo -= 1
            acc += dn
    return {
        "poc": levels[i],
        "vah": levels[hi],
        "val": levels[lo],
        "levels": [{"price": p, "volume": round(vol[p], 6)} for p in levels],
    }
