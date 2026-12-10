"""Krug 121: supply/demand zone (RBR/DBR/RBD/DBD), svježa zona, limit na prvom povratku, 2R.

Predregistrirano u docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.sd121
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.ict64 import HD, YEARS
from lab.ict67 import both
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "sd121"
ALPHA = 0.0125
CRYPTO = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")
CRYPTO_COST = 0.0018
RR, MAX_BARS, MAX_BASE = 2.0, 100, 4


def ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    return df[["open", "high", "low", "close"]].resample(rule).agg(agg).dropna()


def atr(df: pd.DataFrame, n: int = 14) -> np.ndarray:
    h, lo, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - lo, (h - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean().to_numpy()


def zones(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Every base of 1-4 small-body candles between an explosive leg-in and an explosive leg-out."""
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    a = atr(df)
    ema = df["close"].ewm(span=200, adjust=False).mean().to_numpy()
    rng = h - lo
    body = np.abs(c - o)
    small = body < 0.5 * rng
    out = []
    for j in range(15, len(c)):  # j = leg-out bar
        if not (body[j] >= 0.5 * rng[j] and rng[j] >= a[j - 1]):
            continue
        k = j - 1
        while k >= 0 and small[k] and j - k <= MAX_BASE:
            k -= 1
        nb = j - 1 - k
        if nb < 1 or nb > MAX_BASE or k < 14:
            continue
        if not (body[k] >= 0.5 * rng[k] and rng[k] >= a[k - 1]):  # leg-in explosive
            continue
        b0, b1 = k + 1, j
        side = 1 if c[j] > o[j] else -1
        if side == 1:
            prox, dist = max(np.maximum(o[b0:b1], c[b0:b1])), lo[b0:b1].min()
        else:
            prox, dist = min(np.minimum(o[b0:b1], c[b0:b1])), h[b0:b1].max()
        height = abs(prox - dist)
        if height <= 0 or height > 1.5 * a[j - 1]:
            continue
        out.append(
            {"j": j, "side": side, "prox": prox, "dist": dist, "atr": a[j - 1], "trend": (c[j] > ema[j]) == (side == 1)}
        )
    return out


def trades(df: pd.DataFrame, cost_fn, sym: str, tf: str, rng) -> list[dict[str, Any]]:
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    t = df.index
    rows, busy_until = [], -1
    for z in zones(df):
        j, side, prox = z["j"], z["side"], z["prox"]
        f = None
        for i in range(j + 1, min(j + 1 + MAX_BARS, len(c))):
            if (side == 1 and lo[i] <= prox) or (side == -1 and h[i] >= prox):
                f = i
                break
        if f is None or f <= busy_until:
            continue
        if (side == 1 and o[f] < z["dist"]) or (side == -1 and o[f] > z["dist"]):
            continue  # gapped through the whole zone
        fill = prox if (side == 1 and o[f] >= prox) or (side == -1 and o[f] <= prox) else o[f]
        stop = z["dist"] - side * 0.1 * z["atr"]
        target = fill + side * RR * abs(fill - stop)
        ex = min(f + MAX_BARS, len(c))
        ts = pd.Timestamp(t[f])
        ts = ts.tz_convert(None) if ts.tzinfo else ts
        base = {"sym": sym, "tf": tf, "t": ts, "side": side, "trend": bool(z["trend"])}
        got = both(o, h, lo, c, f, fill, side, stop, target, ex, True, cost_fn(fill), rng, base)
        if got:
            rows += got
            busy_until = _exit_bar(h, lo, f, ex, side, stop, target)
    return rows


def _exit_bar(h, lo, f, ex, side, stop, target) -> int:
    hs = (lo[f:ex] <= stop) if side > 0 else (h[f:ex] >= stop)
    ht = (h[f:ex] >= target) if side > 0 else (lo[f:ex] <= target)
    ht[0] = False
    ks = int(np.argmax(hs)) if hs.any() else 10**9
    kt = int(np.argmax(ht)) if ht.any() else 10**9
    k = min(ks, kt)
    return f + k if k < 10**9 else ex - 1


def verdict(d: pd.DataFrame, markets: list[str], need: int) -> dict[str, Any]:
    d = d.sort_values("t")
    r = d["r"].to_numpy()
    s = stats(r)
    if not len(r):
        return s
    half = len(r) // 2
    per = {m: float(d.loc[d.sym == m, "r"].mean()) if (d.sym == m).any() else None for m in markets}
    s.update(
        halves=[float(r[:half].mean()), float(r[half:].mean())],
        ctrl=float(np.nanmean(d["ctrl_r"])),
        markets={m: (round(v, 3) if v is not None else None) for m, v in per.items()},
    )
    checks = {
        "n>=200": s["n"] >= 200,
        "mean>0": s["mean_r"] > 0,
        "p<alpha": s["p"] < ALPHA,
        "markets": sum((v or -1) > 0 for v in per.values()) >= need,
        "halves>0": min(s["halves"]) > 0,
        "above_ctrl": s["mean_r"] > s["ctrl"],
        "no_top5>0": (s["without_top5"] or -1) > 0,
    }
    s["checks"] = checks
    s["pass"] = all(checks.values())
    return s


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1
    from lab.aibots116 import klines

    rng = np.random.default_rng(121)
    rows: list[dict[str, Any]] = []
    for k, v in HD.items():
        m1 = load_m1(v, YEARS)
        rt = COSTS[k].round_trip
        for tf, rule in (("H1", "1h"), ("H4", "4h")):
            rows += trades(ohlc(m1, rule), lambda px, rt=rt: rt, k, tf, rng)
    for sym in CRYPTO:
        h1 = klines(sym, "1h")
        for tf, df in (("H1", h1), ("H4", ohlc(h1, "4h"))):
            rows += trades(df, lambda px: CRYPTO_COST * px, sym, tf, rng)
    d = pd.DataFrame(rows)
    tradfi, allm = list(HD), list(HD) + list(CRYPTO)
    rep: dict[str, Any] = {"round": 121}
    for tf in ("H1", "H4"):
        for var, mask in (("Z1", np.ones(len(d), bool)), ("Z2", d["trend"].to_numpy())):
            x = d[(d.tf == tf) & mask]
            rep[f"{var}_{tf}"] = {
                "all": verdict(x, allm, 6),
                "fx_idx_gold": verdict(x[x.sym.isin(tradfi)], tradfi, 4),
                "crypto": verdict(x[x.sym.isin(CRYPTO)], list(CRYPTO), 3),
            }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    return rep


if __name__ == "__main__":
    rep = run()
    for k, v in rep.items():
        if k == "round":
            continue
        for g, s in v.items():
            print(k, g, {x: (round(y, 4) if isinstance(y, float) else y) for x, y in s.items() if x not in ("checks",)})
            print("   ", s.get("checks"))
