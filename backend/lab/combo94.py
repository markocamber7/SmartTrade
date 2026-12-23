"""Round 94: descriptive portfolio of the three strategies that passed (crypto trend 51A, funding carry 59 B,
RSI(2) NDX 81 P1). 1/3 capital each, monthly rebalance. Pre-registered in docs/EXPERIMENTS.md. NEPOTVRĐENO.

PYTHONPATH=. python -m lab.combo94 <fred81_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

import lab.carry59 as C
import lab.survivor51 as S
from lab.rsi81 import read
from lab.rsi81 import trades as rsi_trades

OUT = Path(__file__).resolve().parent / "output" / "combo94"
RISK = 0.0025
LO, HI = "2019-01-01", "2026-12-01"


def crypto_trend_monthly() -> pd.Series:
    data = {f.stem: pd.read_pickle(f) for f in sorted((S.OUT / "d").glob("*.pkl"))}
    data = {k: v for k, v in data.items() if len(v)}
    uni = S.universe(data)
    cfg = S.StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D"))
    rows = []
    for sym, full in data.items():
        gap = full.index.to_series().diff() > pd.Timedelta(days=3)
        for _, d in full.groupby(gap.cumsum()):
            if len(d) < 90:
                continue
            lg = pd.DataFrame(
                {c: np.log(d[c].clip(lower=1e-12)) for c in ("open", "high", "low", "close")}, index=d.index
            )
            lg["close_time"] = lg.index + pd.Timedelta(days=1)
            b = S.Bars.from_frame(lg, sym, "D")
            ctx = S.Context({"D": b}, S.CRYPTO_COST)
            sigs = S.apply_filters(ctx, cfg, S.finalize(ctx, cfg, S.F.detect_cvd_trend(ctx, cfg.params)))
            tr, _ = S.simulate(b, sigs, S.CRYPTO_COST)
            for t in tr:
                day = pd.Timestamp(int(b.t[t.signal.i]), unit="s", tz="UTC").normalize()
                out = pd.Timestamp(int(b.t[min(t.exit_i, len(b.t) - 1)]), unit="s", tz="UTC").normalize()
                if S.START <= day < S.END and day in uni.index and bool(uni.at[day, sym]):
                    rows.append({"out": out, "r": float(t.r)})
    t = pd.DataFrame(rows)
    m = (t.r * RISK).groupby(t.out.dt.tz_localize(None).dt.to_period("M")).sum()
    return m.set_axis(m.index.to_timestamp())


def carry_monthly() -> pd.Series:
    legs = []
    for i in C.INSTR:
        df = C.fetch(i)
        on = C.rule_b(df)
        on[-1] = False
        r = C.hourly_pnl(df, on)
        legs.append(r.groupby(r.index.tz_localize(None).to_period("M")).apply(lambda x: float((1 + x).prod() - 1)))
    m = pd.concat(legs, axis=1).dropna().mean(axis=1)
    return m.set_axis(m.index.to_timestamp())


def rsi_monthly(d81: Path) -> pd.Series:
    tr = rsi_trades(read(d81, "NASDAQ100"), 10, False)
    tr = tr[tr.t_sig >= "2009-01-01"]
    m = tr.net.groupby(tr.t_out.dt.to_period("M")).sum()
    return m.set_axis(m.index.to_timestamp())


def describe(m: pd.Series) -> dict[str, Any]:
    eq = (1 + m).cumprod()
    yrs = m.groupby(m.index.year).apply(lambda x: float((1 + x).prod() - 1))
    return {
        "months": len(m),
        "annual_pct": float(((eq.iloc[-1]) ** (12 / len(m)) - 1) * 100),
        "sharpe": float(m.mean() / m.std() * np.sqrt(12)) if m.std() > 0 else None,
        "max_dd_pct": float((eq / eq.cummax() - 1).min() * 100),
        "worst_month_pct": float(m.min() * 100),
        "pos_months_pct": float((m > 0).mean() * 100),
        "years_pct": {int(y): round(v * 100, 2) for y, v in yrs.items()},
    }


def run(d81: Path) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    idx = pd.date_range(LO, HI, freq="MS", inclusive="left")
    parts = {
        "crypto_trend": crypto_trend_monthly(),
        "carry": carry_monthly(),
        "rsi2_ndx": rsi_monthly(d81),
    }
    df = pd.DataFrame({k: v.reindex(idx).fillna(0.0) for k, v in parts.items()})
    df["portfolio"] = df[list(parts)].mean(axis=1)
    df.to_csv(OUT / "monthly.csv")
    res = {
        "round": 94,
        "period": [LO, HI],
        "allocation": "1/3 each, monthly rebalance",
        "stats": {k: describe(df[k]) for k in df.columns},
        "corr": df[list(parts)].corr().round(3).to_dict(),
    }
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]))
    for k, v in r["stats"].items():
        print(k, json.dumps(v))
    print("corr", r["corr"])
