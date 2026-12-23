"""Round 108: round-59 funding carry rule B on 13 Deribit USDC perpetual altcoins (pre-registered).

Public Deribit API only, <= 1 request per second; perpetual prices are cached per coin.
PYTHONPATH=. python -m lab.carry108
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import lab.carry59 as C
from engine.stats import p_value_positive_mean
from lab.fund96 import COINS, END, START
from lab.fund96 import fetch as fetch_funding

OUT = Path(__file__).resolve().parent / "output" / "carry108"
COST_SIDE = 0.002


def fetch_perp(coin: str) -> pd.Series:
    cache = OUT / f"{coin}_perp.pkl"
    if cache.exists():
        return pd.read_pickle(cache)
    instr = f"{coin}_USDC-PERPETUAL"
    px, t, end = [], int(START.timestamp() * 1000), int(END.timestamp() * 1000)
    while t < end:
        t2 = min(t + C.WINDOW_MS, end)
        c = C._get(
            "get_tradingview_chart_data",
            {"instrument_name": instr, "start_timestamp": t, "end_timestamp": t2, "resolution": "60"},
        )
        if c.get("status") == "ok":
            px.append(pd.DataFrame({"ts": c["ticks"], "perp": c["close"]}))
        t = t2
    p = pd.concat(px).drop_duplicates("ts")
    s = pd.Series(p["perp"].to_numpy(), index=pd.to_datetime(p["ts"], unit="ms", utc=True)).sort_index()
    OUT.mkdir(parents=True, exist_ok=True)
    s.to_pickle(cache)
    print(coin, len(s), s.index[0], s.index[-1], flush=True)
    return s


def coin_frame(coin: str) -> pd.DataFrame:
    f = fetch_funding(coin)
    p = fetch_perp(coin)
    df = f.join(p.rename("perp"), how="inner").sort_index()
    df = df[(df["index_price"] > 0) & (df["perp"] > 0)]
    return C._align(df)


def hourly_pnl(df: pd.DataFrame, on: np.ndarray) -> pd.Series:
    spot = df["index_price"].pct_change().fillna(0.0)
    short = -df["perp"].pct_change().fillna(0.0)
    fund = df["interest_1h"].fillna(0.0)
    held = pd.Series(on, index=df.index).shift(1).fillna(False).astype(bool)
    r = (spot + short + fund).where(held, 0.0)
    flips = held.astype(int).diff().abs().fillna(held.astype(int))
    return r - flips * COST_SIDE


def run() -> dict[str, Any]:
    legs, per = {}, {}
    for coin in COINS:
        df = coin_frame(coin)
        if len(df) < 24 * 60:
            per[coin] = {"hours": len(df), "skipped": True}
            continue
        on = C.rule_b(df)
        on[-1] = False
        r = hourly_pnl(df, on)
        mo = r.groupby(r.index.tz_localize(None).to_period("M")).apply(lambda x: float((1 + x).prod() - 1))
        mo.index = mo.index.to_timestamp()
        legs[coin] = mo
        per[coin] = {
            "hours": len(df),
            "first": str(df.index[0]),
            "mean_month_pct": round(float(mo.mean()) * 100, 3),
            "time_in_market_pct": round(float(on.mean()) * 100, 1),
            "mean_funding_apy_pct": round(float(df["interest_1h"].mean()) * 24 * 365 * 100, 2),
            "worst_month_pct": round(float(mo.min()) * 100, 2),
        }
    pooled = pd.concat(legs, axis=1).mean(axis=1, skipna=True).sort_index()
    m = pooled.to_numpy()
    half = len(m) // 2
    years = pooled.groupby(pooled.index.year).apply(lambda x: float((1 + x).prod() - 1))
    full = {int(k): v for k, v in years.items() if (pooled.index.year == k).sum() == 12}
    ann = float((1 + m).prod() ** (12 / len(m)) - 1)
    pos_coins = sum(1 for v in per.values() if v.get("mean_month_pct", -1) > 0)
    res = {
        "round": 108,
        "months": len(m),
        "mean_month_pct": round(float(m.mean()) * 100, 3),
        "p": round(p_value_positive_mean(m), 5),
        "halves_pct": [round(float(m[:half].mean()) * 100, 3), round(float(m[half:].mean()) * 100, 3)],
        "annual_pct": round(ann * 100, 2),
        "worst_month_pct": round(float(m.min()) * 100, 2),
        "years_pct": {str(k): round(v * 100, 2) for k, v in years.items()},
        "full_years_pos": f"{sum(v > 0 for k, v in full.items() if 2023 <= k <= 2025)}/3",
        "coins_pos": pos_coins,
        "per_coin": per,
    }
    res["passed"] = bool(
        m.mean() > 0
        and res["p"] < 0.025
        and min(res["halves_pct"]) > 0
        and sum(v > 0 for k, v in full.items() if 2023 <= k <= 2025) >= 2
        and ann >= 0.04
        and m.min() > -0.05
        and pos_coins >= 8
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1))
