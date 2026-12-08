"""Round 59: crypto funding carry (long spot/collateral, short perpetual) on Deribit.

Public Deribit API only, <= 1 request per second. See docs/EXPERIMENTS.md (Krug 59).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "carry59"
API = "https://www.deribit.com/api/v2/public/"
INSTR = ["BTC-PERPETUAL", "ETH-PERPETUAL"]
END = pd.Timestamp("2026-12-01", tz="UTC")
COST_SIDE = 0.001 + 0.0005
WINDOW_MS = 30 * 24 * 3600 * 1000
ENTER_APY, EXIT_APY = 0.10, 0.0
ALPHA = 0.025


def _get(method: str, params: dict[str, Any]) -> Any:
    for k in range(4):
        try:
            r = requests.get(API + method, params=params, timeout=30)
            r.raise_for_status()
            return r.json()["result"]
        except (requests.RequestException, KeyError):
            time.sleep(5 * (k + 1))
        finally:
            time.sleep(1.0)
    raise RuntimeError(f"Deribit {method} failed")


def fetch(instr: str) -> pd.DataFrame:
    cache = OUT / f"{instr}_1h.pkl"
    if cache.exists():
        return _align(pd.read_pickle(cache))
    start = int(pd.Timestamp("2018-08-01", tz="UTC").timestamp() * 1000)
    end = int(END.timestamp() * 1000)
    fr, px = [], []
    t = start
    while t < end:
        t2 = min(t + WINDOW_MS, end)
        f = _get("get_funding_rate_history", {"instrument_name": instr, "start_timestamp": t, "end_timestamp": t2})
        fr.extend(f)
        c = _get(
            "get_tradingview_chart_data",
            {"instrument_name": instr, "start_timestamp": t, "end_timestamp": t2, "resolution": "60"},
        )
        if c.get("status") == "ok":
            px.append(pd.DataFrame({"ts": c["ticks"], "perp": c["close"]}))
        t = t2
        print(instr, pd.Timestamp(t, unit="ms").date(), len(fr), flush=True)
    f = pd.DataFrame(fr).drop_duplicates("timestamp")
    f.index = pd.to_datetime(f["timestamp"], unit="ms", utc=True)
    p = pd.concat(px).drop_duplicates("ts")
    p.index = pd.to_datetime(p["ts"], unit="ms", utc=True)
    df = f[["interest_1h", "index_price"]].join(p[["perp"]], how="inner").sort_index()
    df = df[df.index < END]
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(cache)
    return _align(df)


def _align(df: pd.DataFrame) -> pd.DataFrame:
    """Chart ticks are bar OPEN times, so a bar's close is the price one hour later.

    The cache stores perp close keyed by bar open; shift it to the time it was observed so
    it lines up with index_price (hourly return correlation 0.996 after, -0.02 before).
    """
    out = df.copy()
    out["perp"] = df["perp"].shift(freq="1h").reindex(df.index)
    return out.dropna(subset=["perp"])


def hourly_pnl(df: pd.DataFrame, on: np.ndarray) -> pd.Series:
    """Hourly return of the carry for bars where position is held over (t-1, t]."""
    s, p = df["index_price"], df["perp"]
    spot = s.pct_change().fillna(0.0)
    short = -p.pct_change().fillna(0.0)
    fund = df["interest_1h"].fillna(0.0)
    held = pd.Series(on, index=df.index).shift(1).fillna(False).astype(bool)
    r = (spot + short + fund).where(held, 0.0)
    flips = held.astype(int).diff().abs().fillna(held.astype(int))
    return r - flips * COST_SIDE  # each open/close pays spot + perp taker


def rule_b(df: pd.DataFrame) -> np.ndarray:
    daily = df["interest_1h"].resample("1D").sum()
    apy7 = daily.rolling(7).mean().shift(1) * 365
    apy3 = daily.rolling(3).mean().shift(1) * 365
    state, out = False, []
    for a7, a3 in zip(apy7.to_numpy(), apy3.to_numpy(), strict=True):
        if not state and a7 > ENTER_APY:
            state = True
        elif state and a3 < EXIT_APY:
            state = False
        out.append(state)
    d = pd.Series(out, index=daily.index)
    return np.array(d.reindex(df.index.floor("1D")).fillna(False).to_numpy(), dtype=bool)


def evaluate(monthly: pd.Series) -> dict[str, Any]:
    m = monthly.to_numpy()
    half = len(m) // 2
    years = monthly.groupby(monthly.index.year).apply(lambda x: float((1 + x).prod() - 1))
    ann = float((1 + m).prod() ** (12 / len(m)) - 1)
    res = {
        "months": len(m),
        "mean_month_pct": round(float(m.mean()) * 100, 3),
        "annual_pct": round(ann * 100, 2),
        "p": round(float(p_value_positive_mean(m)), 5),
        "h1_pct": round(float(m[:half].mean()) * 100, 3),
        "h2_pct": round(float(m[half:].mean()) * 100, 3),
        "worst_month_pct": round(float(m.min()) * 100, 2),
        "years_pct": {str(k): round(v * 100, 2) for k, v in years.items()},
        "pos_months_pct": round(float((m > 0).mean()) * 100, 1),
    }
    full_years = {k: v for k, v in years.items() if (monthly.index.year == k).sum() == 12}
    res["years_positive"] = f"{sum(v > 0 for v in full_years.values())}/{len(full_years)}"
    pv = float(p_value_positive_mean(m))
    h1, h2 = float(m[:half].mean()), float(m[half:].mean())
    res["pass"] = bool(
        m.mean() > 0
        and pv < ALPHA
        and h1 > 0
        and h2 > 0
        and ann >= 0.04
        and m.min() > -0.05
        and sum(v > 0 for v in full_years.values()) >= 5
    )
    return res


def run() -> dict[str, Any]:
    data = {i: fetch(i) for i in INSTR}
    res: dict[str, Any] = {}
    for name in ("A", "B"):
        legs = []
        for i, df in data.items():
            on = np.ones(len(df), bool) if name == "A" else rule_b(df)
            on[-1] = False  # close at the end
            r = hourly_pnl(df, on)
            mo = r.groupby(r.index.to_period("M")).apply(lambda x: float((1 + x).prod() - 1))
            res[f"{name}/{i}"] = evaluate(mo.set_axis(mo.index.to_timestamp()))
            res[f"{name}/{i}"]["time_in_market_pct"] = round(float(on.mean()) * 100, 1)
            legs.append(mo)
        both = pd.concat(legs, axis=1).dropna()
        pooled = both.mean(axis=1)
        res[f"{name}/pooled"] = evaluate(pooled.set_axis(pooled.index.to_timestamp()))
        print(name, json.dumps(res[f"{name}/pooled"]), flush=True)
    for i, df in data.items():
        res[f"info/{i}"] = {
            "first": str(df.index[0]),
            "last": str(df.index[-1]),
            "hours": len(df),
            "mean_funding_apy_pct": round(float(df["interest_1h"].mean()) * 24 * 365 * 100, 2),
        }
    (OUT / "report.json").write_text(json.dumps(res, indent=2))
    return res


if __name__ == "__main__":
    run()
    sys.exit(0)
