"""Krug 208: IBS and Connors Double 7s on daily OHLC (OANDA H1 -> D, NY rollover), indices primary, FX/gold informative.

PYTHONPATH=. python -m lab.ibs208
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from engine.data import resample

O = Path(__file__).parent / "output"
IDX = ["SPX500USD", "NAS100USD", "US30USD", "DE30EUR", "UK100GBP", "JP225USD"]
FX = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]
COST, SWAP = 0.0003, 0.0002
A, MID, B = (pd.Timestamp(x, tz="UTC") for x in ("2005-01-01", "2016-01-01", "2026-12-01"))


def daily(sym: str) -> pd.DataFrame:
    h1 = pd.read_pickle(O / "hunt205" / f"{sym}_H1.pkl")
    d = resample(h1, "D").dropna(subset=["open", "close"])
    return d[d["high"] > d["low"]]


def trades(d: pd.DataFrame, model: str) -> list[tuple[pd.Timestamp, float, int]]:
    c, h, lo = d["close"].to_numpy(), d["high"].to_numpy(), d["low"].to_numpy()
    n = len(c)
    sma = pd.Series(c).rolling(200).mean().to_numpy()
    out, i = [], 200
    while i < n - 1:
        if model == "IBS":
            ok = (c[i] - lo[i]) / (h[i] - lo[i]) < 0.2
            j = i + 1 if ok else None
        else:
            ok = c[i] > sma[i] and c[i] <= c[i - 6 : i + 1].min()
            j = None
            if ok:
                j = min(i + 20, n - 1)
                for k in range(i + 1, min(i + 20, n - 1) + 1):
                    if c[k] >= c[k - 6 : k + 1].max():
                        j = k
                        break
        if ok and j is not None:
            nights = (d.index[j] - d.index[i]).days
            out.append((d.index[i], c[j] / c[i] - 1 - COST - SWAP * nights, j - i))
            i = j
        i += 1
    return out


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def control(d: pd.DataFrame, holds: list[int], rng: np.random.Generator) -> float:
    c = d["close"].to_numpy()
    idx = np.flatnonzero((d.index >= A) & (d.index < B))
    idx = idx[idx < len(c) - 21]
    starts = rng.choice(idx, size=len(holds))
    r = [c[s + k] / c[s] - 1 - COST - SWAP * (d.index[s + k] - d.index[s]).days for s, k in zip(starts, holds,
                                                                                              strict=True)]
    return float(np.mean(r)) if r else 0.0


def evaluate(syms: list[str], model: str, rng: np.random.Generator, ctrl: bool) -> dict:
    allr, per, frames, holds = [], {}, {}, {}
    for s in syms:
        d = daily(s)
        t = [x for x in trades(d, model) if A <= x[0] < B]
        frames[s], holds[s] = d, [x[2] for x in t]
        per[s] = round(float(np.mean([x[1] for x in t])) * 100, 4) if t else None
        allr += t
    r = np.array([x[1] for x in allr])
    h1 = np.array([x[1] for x in allr if x[0] < MID])
    h2 = np.array([x[1] for x in allr if x[0] >= MID])
    years = (B - A).days / 365.25
    row = {
        "n": len(r), "mean_pct": round(float(r.mean() * 100), 4), "p": round(p1(r), 6),
        "win": round(float((r > 0).mean()), 3), "h1_pct": round(float(h1.mean() * 100), 4),
        "h2_pct": round(float(h2.mean() * 100), 4), "po_simbolu_pct": per,
        "god_pct_po_simbolu_1x": round(float(r.sum() / len(syms) / years * 100), 2),
    }
    if ctrl:
        means = []
        for _ in range(1000):
            m = [control(frames[s], holds[s], rng) for s in syms if holds[s]]
            w = [len(holds[s]) for s in syms if holds[s]]
            means.append(float(np.average(m, weights=w)))
        row["ctrl_p95_pct"] = round(float(np.percentile(means, 95) * 100), 4)
        row["prolaz"] = bool(
            row["n"] >= 100 and row["mean_pct"] > 0 and row["p"] < 0.025 and row["h1_pct"] > 0 and row["h2_pct"] > 0
            and sum((v or 0) > 0 for v in per.values()) >= 4 and row["mean_pct"] > row["ctrl_p95_pct"]
        )
    return row


def main() -> None:
    rng = np.random.default_rng(208)
    res = {}
    for model in ("IBS", "D7"):
        res[model] = evaluate(IDX, model, rng, True)
        res[model + "_forex_info"] = evaluate(FX, model, rng, False)
        res[model + "_zlato_info"] = evaluate(["XAUUSD"], model, rng, False)
        for k in (model, model + "_forex_info", model + "_zlato_info"):
            print(k, json.dumps(res[k]), flush=True)
    (O / "ibs208.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
