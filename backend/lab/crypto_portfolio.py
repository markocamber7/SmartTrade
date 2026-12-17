"""Portfolio view of the locked crypto daily trend on all tested coins (BTC, ETH + round 14 + round 19)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.costs import CRYPTO_COST
from engine.data import Bars
from engine.simulator import simulate
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals

ROOT = Path(__file__).resolve().parents[2] / "data" / "raw"
CFG = StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D"))
RISK = 0.01


def daily_frame(f: Path) -> pd.DataFrame:
    df = pd.read_csv(f)
    df.index = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    d = pd.DataFrame({c: np.log(df[c].astype(float)) for c in ("open", "high", "low", "close")}, index=df.index)
    d["close_time"] = d.index + pd.Timedelta(days=1)
    return d


def trades() -> pd.DataFrame:
    files = sorted((ROOT / "crypto_d").glob("*_D.csv")) + sorted((ROOT / "crypto_d2").glob("*_D.csv"))
    rows = []
    for f in files:
        sym = f.name.split("_")[0]
        b = Bars.from_frame(daily_frame(f), sym, "D")
        for t in simulate(b, generate_signals(Context({"D": b}, CRYPTO_COST), CFG), CRYPTO_COST)[0]:
            rows.append(
                {
                    "symbol": sym,
                    "entry": pd.Timestamp(int(b.t[t.fill_i]), unit="s", tz="UTC"),
                    "exit": pd.Timestamp(int(b.ct[t.exit_i]), unit="s", tz="UTC"),
                    "r": t.r,
                    "direction": t.direction,
                }
            )
    # BTC/ETH from the M5 files (daily bars derived)
    from engine.data import resample
    from lab import crypto as C

    for sym in ("BTCUSDT", "ETHUSDT"):
        m5 = C.load_m5(sym, None)
        b = Bars.from_frame(resample(m5, "D"), sym, "D")
        for t in simulate(b, generate_signals(Context({"D": b}, CRYPTO_COST), CFG), CRYPTO_COST)[0]:
            rows.append(
                {
                    "symbol": sym,
                    "entry": pd.Timestamp(int(b.t[t.fill_i]), unit="s", tz="UTC"),
                    "exit": pd.Timestamp(int(b.ct[t.exit_i]), unit="s", tz="UTC"),
                    "r": t.r,
                    "direction": t.direction,
                }
            )
    return pd.DataFrame(rows).sort_values("exit").reset_index(drop=True)


def report(df: pd.DataFrame, since: str = "2020-01-01") -> dict:
    d = df[df["entry"] >= pd.Timestamp(since, tz="UTC")].copy()
    weeks = (d["exit"].max() - d["entry"].min()).days / 7
    eq = (1 + RISK * d["r"]).cumprod()
    dd = float((1 - eq / eq.cummax()).max())
    years = (d["exit"].max() - d["entry"].min()).days / 365.25
    # concurrent open positions (correlation risk: crypto moves together)
    ev = pd.concat([pd.Series(1, index=d["entry"]), pd.Series(-1, index=d["exit"])]).sort_index().cumsum()
    by_year = d.groupby(d["exit"].dt.year)["r"].agg(["count", "mean", "sum"])
    month_r = d.groupby(d["exit"].dt.to_period("M"))["r"].sum()
    return {
        "since": since,
        "coins": int(d["symbol"].nunique()),
        "n": int(len(d)),
        "per_week": len(d) / weeks,
        "win": float((d["r"] > 0).mean()),
        "mean_r": float(d["r"].mean()),
        "avg_win": float(d.loc[d["r"] > 0, "r"].mean()),
        "avg_loss": float(d.loc[d["r"] <= 0, "r"].mean()),
        "account_growth_pct": float((eq.iloc[-1] - 1) * 100),
        "cagr_pct": float((eq.iloc[-1] ** (1 / years) - 1) * 100),
        "max_drawdown_pct": dd * 100,
        "max_open_positions": int(ev.max()),
        "positive_months_pct": float((month_r > 0).mean() * 100),
        "by_year": {
            int(y): {
                "n": int(r["count"]),
                "mean_r": float(r["mean"]),
                "sum_r": float(r["sum"]),
                "pct_at_1pct": float(r["sum"]),
            }
            for y, r in by_year.iterrows()
        },
    }


if __name__ == "__main__":
    df = trades()
    out = {"all_2020": report(df, "2020-01-01"), "all_2018": report(df, "2018-01-01")}
    (Path(__file__).resolve().parent / "output" / "crypto_portfolio.json").write_text(json.dumps(out, indent=1))
    for k, v in out.items():
        print(k, {x: (round(y, 3) if isinstance(y, float) else y) for x, y in v.items() if x != "by_year"})
    for y, v in out["all_2020"]["by_year"].items():
        print(f"  {y}: n={v['n']:3d} Ø={v['mean_r']:+.3f}R  Σ={v['sum_r']:+.1f}R")
