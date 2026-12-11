"""Round 96: round-95 rule F1 (APY7 < 0 -> long spot 7 days) on 13 Deribit USDC perpetual altcoins. Pre-registered.

Public Deribit API only, <= 1 request per second; hourly funding history is cached per coin.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import lab.carry59 as C
from lab.fund95 import COST, HOLD
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "fund96"
COINS = ["ADA", "ALGO", "AVAX", "BCH", "DOGE", "DOT", "LINK", "LTC", "NEAR", "SOL", "TRX", "UNI", "XRP"]
START = pd.Timestamp("2022-03-01", tz="UTC")
END = pd.Timestamp("2026-12-01", tz="UTC")


def fetch(coin: str) -> pd.DataFrame:
    cache = OUT / f"{coin}_1h.pkl"
    if cache.exists():
        return pd.read_pickle(cache)
    instr = f"{coin}_USDC-PERPETUAL"
    rows, t, end = [], int(START.timestamp() * 1000), int(END.timestamp() * 1000)
    while t < end:
        t2 = min(t + C.WINDOW_MS, end)
        rows.extend(
            C._get("get_funding_rate_history", {"instrument_name": instr, "start_timestamp": t, "end_timestamp": t2})
        )
        t = t2
    df = pd.DataFrame(rows).drop_duplicates("timestamp")
    df.index = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    df = df[["interest_1h", "index_price"]].sort_index()
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(cache)
    print(coin, len(df), df.index[0], df.index[-1], flush=True)
    return df


def daily(df: pd.DataFrame) -> pd.DataFrame:
    d = pd.DataFrame(
        {"spot": df["index_price"].resample("1D").last(), "fund": df["interest_1h"].resample("1D").sum()}
    ).dropna()
    d = d[d["spot"] > 0]
    d["apy7"] = d["fund"].rolling(7).mean() * 365
    return d


def trades(d: pd.DataFrame) -> pd.DataFrame:
    a, s = d["apy7"].to_numpy(), d["spot"].to_numpy()
    rows, i = [], 7
    while i < len(d) - HOLD:
        if a[i] < 0:
            j = i + HOLD
            g = s[j] / s[i] - 1
            rows.append({"t": d.index[i], "gross": g, "net": g - COST})
            i = j
        else:
            i += 1
    return pd.DataFrame(rows)


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(96)
    per, days = {}, {}
    for c in COINS:
        d = daily(fetch(c))
        days[c] = d
        per[c] = trades(d)
    allt = pd.concat([t.assign(sym=c) for c, t in per.items() if len(t)]).sort_values("t").reset_index(drop=True)
    st = stats(allt.net.to_numpy())
    half = len(allt) // 2
    halves = [float(allt.net.iloc[:half].mean()), float(allt.net.iloc[half:].mean())]
    ctrl = np.zeros(1000)
    for c, t in per.items():
        if not len(t):
            continue
        s = days[c]["spot"].to_numpy()
        for m in range(1000):
            e = rng.integers(7, len(s) - HOLD, size=len(t))
            ctrl[m] += float((s[e + HOLD] / s[e] - 1 - COST).sum())
    ctrl /= len(allt)
    p95 = float(np.percentile(ctrl, 95))
    by = {c: {"n": len(t), "mean": float(t.net.mean()) if len(t) else None} for c, t in per.items()}
    elig = [v for v in by.values() if v["n"] >= 5]
    share = sum(v["mean"] > 0 for v in elig) / len(elig) if elig else 0.0
    ok = bool(
        st["n"] >= 50
        and st["mean_r"] > 0
        and st["p"] < 0.05
        and min(halves) > 0
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] > p95
        and share >= 0.6
    )
    yrs = allt.groupby(allt.t.dt.year).net.agg(["count", "mean"])
    res = {
        "round": 96,
        **st,
        "gross_mean": float(allt.gross.mean()),
        "halves": halves,
        "control_mean": float(ctrl.mean()),
        "control_p95": p95,
        "coins_positive_share": share,
        "by_coin": by,
        "by_year": {int(y): [int(r["count"]), round(r["mean"] * 100, 2)] for y, r in yrs.iterrows()},
        "pass": ok,
    }
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
