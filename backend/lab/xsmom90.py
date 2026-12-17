"""Round 90: cross-sectional crypto momentum, weekly rebalance, survivorship-free universe (round 51).

Long top 20 % of the point-in-time top-50 Binance USDT universe by past L-day return, equal weight, Sunday close →
Sunday close. Cost 0.09 % per side on actual turnover. Benchmark = equal-weight universe (gross). Pre-registered in
docs/EXPERIMENTS.md (Krug 90). Informational, not financial advice.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.ict66 import bh
from lab.survivor51 import universe

DATA = Path(__file__).parent / "output" / "survivor51" / "d"
OUT = Path(__file__).parent / "output" / "xsmom90"
LOOKBACKS = [7, 14, 21, 28]
SIDE_COST = 0.0009
START = pd.Timestamp("2018-01-07", tz="UTC")
END = pd.Timestamp("2026-11-29", tz="UTC")
PERIODS = {
    "train": ("2018-01-01", "2021-12-31"),
    "val": ("2022-01-01", "2023-12-31"),
    "test": ("2024-01-01", "2026-12-31"),
}
N_CONTROL = 200


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    data = {f.stem: pd.read_pickle(f) for f in sorted(DATA.glob("*.pkl"))}
    data = {k: v for k, v in data.items() if len(v)}
    uni = universe(data)
    close = pd.DataFrame({s: d["close"] for s, d in data.items()}).sort_index()
    days = pd.date_range(close.index[0], close.index[-1], freq="D", tz="UTC")
    close = close.reindex(days)
    uni = uni.reindex(days).fillna(False).astype(bool)
    return close, uni


def week_returns(close: pd.DataFrame, t: pd.Timestamp) -> pd.Series:
    """Close(t) → close(t+7); a coin that stops trading is closed on its last price (rest of week cash)."""
    win = close.loc[t : t + pd.Timedelta(days=7)]
    last = win.ffill().iloc[-1]
    return last / win.iloc[0] - 1


def n_top(n: int) -> int:
    return max(2, round(0.2 * n))


def simulate(close: pd.DataFrame, uni: pd.DataFrame, look: int, rng: np.random.Generator | None = None) -> pd.DataFrame:
    sundays = [d for d in close.index if d.dayofweek == 6 and START <= d <= END - pd.Timedelta(days=7)]
    rows = []
    w_prev = pd.Series(dtype=float)
    for t in sundays:
        c0 = close.loc[t]
        elig = uni.loc[t] & c0.notna()
        past = close.loc[t - pd.Timedelta(days=look)]
        elig = elig & past.notna()
        names = elig[elig].index
        if len(names) < 5:
            continue
        mom = (c0[names] / past[names] - 1).sort_values(ascending=False)
        k = n_top(len(names))
        if rng is None:
            pick = list(mom.index[:k])
            bottom = list(mom.index[-k:])
        else:
            pick = list(rng.choice(np.array(names), size=k, replace=False))
            bottom = pick
        r = week_returns(close, t)
        r = r.fillna(0.0)
        w_new = pd.Series(1.0 / k, index=pick)
        turnover = w_new.sub(w_prev, fill_value=0.0).abs().sum()
        gross = float(r[pick].mean())
        net = gross - turnover * SIDE_COST
        drift = w_new * (1 + r[pick])
        w_prev = drift / drift.sum() if drift.sum() > 0 else pd.Series(dtype=float)
        rows.append(
            {
                "t": t,
                "gross": gross,
                "net": net,
                "turnover": float(turnover),
                "bench": float(r[names].mean()),
                "bottom": float(r[bottom].mean()),
                "k": k,
                "n_elig": len(names),
            }
        )
    df = pd.DataFrame(rows).set_index("t")
    df["excess"] = df["net"] - df["bench"]
    return df


def summarize(df: pd.DataFrame) -> dict[str, Any]:
    ex = df["excess"].to_numpy()
    p = p_value_positive_mean(ex)
    srt = np.sort(ex)
    out: dict[str, Any] = {
        "weeks": len(df),
        "mean_excess": float(ex.mean()),
        "p": p,
        "excess_wo_top5": float(srt[:-5].mean()) if len(srt) > 5 else float("nan"),
        "mean_net": float(df["net"].mean()),
        "total_net": float(np.prod(1 + df["net"]) - 1),
        "total_bench": float(np.prod(1 + df["bench"]) - 1),
        "sharpe_net": float(df["net"].mean() / df["net"].std() * np.sqrt(52)),
        "sharpe_bench": float(df["bench"].mean() / df["bench"].std() * np.sqrt(52)),
        "turnover": float(df["turnover"].mean()),
        "ls_mean": float((df["gross"] - df["bottom"]).mean()),
        "bottom_mean": float(df["bottom"].mean()),
    }
    eq = np.cumprod(1 + df["net"].to_numpy())
    out["max_dd_net"] = float((eq / np.maximum.accumulate(eq) - 1).min())
    for name, (a, b) in PERIODS.items():
        sub = df.loc[a:b]
        out[name] = {
            "weeks": len(sub),
            "mean_excess": float(sub["excess"].mean()),
            "total_net": float(np.prod(1 + sub["net"]) - 1),
            "total_bench": float(np.prod(1 + sub["bench"]) - 1),
        }
    years = df.groupby(df.index.year)
    out["years_excess"] = {int(y): float(g["excess"].mean()) for y, g in years}
    out["years_net"] = {int(y): float(np.prod(1 + g["net"]) - 1) for y, g in years}
    # informational: hold only when benchmark index above its 20-week mean
    idx = np.cumprod(1 + df["bench"].shift(1).fillna(0))
    on = (idx > idx.rolling(20, min_periods=20).mean()).to_numpy()
    filt = np.where(on, df["net"].to_numpy(), 0.0)
    out["filter_total_net"] = float(np.prod(1 + filt) - 1)
    out["filter_sharpe"] = float(filt.mean() / filt.std() * np.sqrt(52)) if filt.std() > 0 else 0.0
    out["filter_test_total"] = float(np.prod(1 + filt[df.index >= pd.Timestamp("2024-01-01", tz="UTC")]) - 1)
    return out


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    close, uni = load()
    rng = np.random.default_rng(90)
    ctrl = [float(simulate(close, uni, 28, rng)["excess"].mean()) for _ in range(N_CONTROL)]
    p95 = float(np.percentile(ctrl, 95))
    res: dict[str, Any] = {"round": 90, "control_mean": float(np.mean(ctrl)), "control_p95": p95, "by_L": {}}
    for look in LOOKBACKS:
        df = simulate(close, uni, look)
        df.to_csv(OUT / f"L{look}.csv")
        res["by_L"][look] = summarize(df)
    ps = np.array([res["by_L"][k]["p"] for k in LOOKBACKS])
    adj = bh(ps, 0.05)
    for k, ok_bh in zip(LOOKBACKS, adj, strict=True):
        s = res["by_L"][k]
        s["bh_pass"] = bool(ok_bh)
        s["pass"] = bool(
            s["mean_excess"] > 0
            and ok_bh
            and all(s[p]["mean_excess"] > 0 for p in PERIODS)
            and s["excess_wo_top5"] > 0
            and s["total_net"] > 0
            and s["test"]["total_net"] > 0
            and s["mean_excess"] > p95
        )
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps(r, indent=1, default=str)[:6000])
