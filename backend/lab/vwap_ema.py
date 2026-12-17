"""Round 46: "EMA + VWAP cross" from a TikTok video (Roboquant advert), pre-registered in docs/EXPERIMENTS.md.

M3, daily anchored VWAP (00:00 UTC, real Binance volume), EMA 9 (variant EMA 20).
Short: EMA below VWAP, the candle's high reaches VWAP and it closes below -> short at the close, stop at that high,
exit when a candle closes above the EMA. Long mirrored. One position at a time. Cost 0.18 % per round trip.

    PYTHONPATH=. python -m lab.vwap_ema
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "vwap_ema"
SYMBOLS = ["BTCUSDT", "ETHUSDT"]
START, SPLIT, END = (pd.Timestamp(x, tz="UTC") for x in ("2023-01-01", "2025-01-01", "2026-12-01"))
COST = 0.0018
ALPHA = 0.05 / 2


def load(sym: str) -> pd.DataFrame:
    from lab import hunt as H

    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{sym}_M3.pkl"
    if f.exists():
        return pd.read_pickle(f)
    H.INTERVAL.setdefault("M3", ("3m", 180_000))
    df = H.fetch(sym, "M3", START, END)
    df = df[(df.index >= START) & (df.index < END)]
    df.to_pickle(f)
    return df


def vwap(df: pd.DataFrame) -> np.ndarray:
    tp = (df["high"] + df["low"] + df["close"]) / 3
    day = df.index.floor("D")
    pv = (tp * df["volume"]).groupby(day).cumsum()
    v = df["volume"].groupby(day).cumsum()
    return (pv / v.replace(0, np.nan)).to_numpy()


def trades(df: pd.DataFrame, ema_n: int = 9) -> list[dict[str, Any]]:
    o, h, lo, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    e = df["close"].ewm(span=ema_n, adjust=False).mean().to_numpy()
    vw = vwap(df)
    idx = df.index
    out: list[dict[str, Any]] = []
    i, n = 0, len(c)
    while i < n - 1:
        side = 0
        if np.isfinite(vw[i]):
            if e[i] < vw[i] and h[i] >= vw[i] > c[i]:
                side = -1
            elif e[i] > vw[i] and lo[i] <= vw[i] < c[i]:
                side = 1
        if side == 0:
            i += 1
            continue
        entry, stop = c[i], (h[i] if side < 0 else lo[i])
        risk = abs(entry - stop)
        if risk <= 0:
            i += 1
            continue
        px, j, why = c[n - 1], n - 1, "kraj"
        for j in range(i + 1, n):
            if (h[j] >= stop) if side < 0 else (lo[j] <= stop):
                px = max(stop, o[j]) if side < 0 else min(stop, o[j])
                why = "SL"
                break
            if (c[j] > e[j]) if side < 0 else (c[j] < e[j]):
                px, why = c[j], "EMA"
                break
        net = ((px - entry) * side - COST * entry) / risk
        out.append(
            {
                "t": idx[i],
                "side": side,
                "r": float(net),
                "gross_r": float((px - entry) * side / risk),
                "risk_pct": float(risk / entry),
                "why": why,
            }
        )
        i = j + 1
    return out


def summary(tr: list[dict[str, Any]]) -> dict[str, Any]:
    r = np.array([t["r"] for t in tr])
    if not len(r):
        return {"n": 0}
    g = np.array([t["gross_r"] for t in tr])
    win, loss = r[r > 0], r[r <= 0]
    return {
        "n": int(len(r)),
        "mean_r": float(r.mean()),
        "gross_mean_r": float(g.mean()),
        "p": float(p_value_positive_mean(r)),
        "win": float((r > 0).mean()),
        "gross_win": float((g > 0).mean()),
        "pf": float(win.sum() / -loss.sum()) if loss.sum() < 0 else None,
        "median_stop_pct": float(np.median([t["risk_pct"] for t in tr]) * 100),
        "cost_in_r_median": float(COST / np.median([t["risk_pct"] for t in tr])),
    }


def run() -> dict[str, Any]:
    res: dict[str, Any] = {"variants": {}}
    for ema_n in (9, 20):
        allt: dict[str, list[dict[str, Any]]] = {"train": [], "test": []}
        per = {}
        for s in SYMBOLS:
            tr = trades(load(s), ema_n)
            per[s] = {
                "train": summary([t for t in tr if t["t"] < SPLIT]),
                "test": summary([t for t in tr if t["t"] >= SPLIT]),
            }
            allt["train"] += [t for t in tr if t["t"] < SPLIT]
            allt["test"] += [t for t in tr if t["t"] >= SPLIT]
        te = summary(allt["test"])
        ok = te["n"] >= 100 and te["mean_r"] > 0 and te["p"] < ALPHA
        res["variants"][f"EMA{ema_n}"] = {
            "train": summary(allt["train"]),
            "test": te,
            "per_symbol": per,
            "passes": bool(ok and not ((te.get("pf") or 0) > 2 or te["win"] > 0.7)),
        }
    res["video_claim"] = {"n": 396, "win": 0.566, "pf": 1.92, "sharpe": 1.66, "market": "nepoznato (reklama)"}
    res["no_volume"] = "FX, zlato i indeksi (HistData) nemaju volumen, pa VWAP ne postoji: nema testa."
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
