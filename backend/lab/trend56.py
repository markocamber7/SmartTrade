"""Round 56: ensemble of crypto trend lookbacks on the round-51 universe (portfolio construction, pre-registered).

PYTHONPATH=. python -m lab.trend56
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import CRYPTO_COST
from engine.data import Bars
from engine.simulator import simulate
from engine.strategies import families as F
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, apply_filters, finalize
from lab import survivor51 as S

OUT = Path(__file__).resolve().parent / "output" / "trend56"
LOOKS = [20, 40, 60, 90, 120]
RISK_SINGLE = 0.25  # % of account per trade
RISK_ENS = RISK_SINGLE / len(LOOKS)


def trades(sym: str, d: pd.DataFrame, n: int) -> list[dict[str, Any]]:
    lg = pd.DataFrame({c: np.log(d[c].clip(lower=1e-12)) for c in ("open", "high", "low", "close")}, index=d.index)
    lg["close_time"] = lg.index + pd.Timedelta(days=1)
    b = Bars.from_frame(lg, sym, "D")
    ctx = Context({"D": b}, CRYPTO_COST)
    cfg = StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=n, tf="D"))
    sigs = apply_filters(ctx, cfg, finalize(ctx, cfg, F.detect_cvd_trend(ctx, cfg.params)))
    tr, _ = simulate(b, sigs, CRYPTO_COST)
    day = lambda i: pd.Timestamp(int(b.t[i]), unit="s", tz="UTC").normalize()  # noqa: E731
    return [{"sym": sym, "day": day(t.signal.i), "exit": day(t.exit_i), "r": float(t.r), "n": n} for t in tr]


def collect(data: dict[str, pd.DataFrame], uni: pd.DataFrame, n: int) -> pd.DataFrame:
    rows = []
    for s, full in data.items():
        gap = full.index.to_series().diff() > pd.Timedelta(days=3)
        for _, d in full.groupby(gap.cumsum()):
            if len(d) < n + 30:
                continue
            for t in trades(s, d, n):
                if S.START <= t["day"] < S.END and t["day"] in uni.index and bool(uni.at[t["day"], s]):
                    rows.append(t)
    return pd.DataFrame(rows)


def portfolio(t: pd.DataFrame, risk_pct: float) -> dict[str, Any]:
    m = t.assign(ret=t["r"] * risk_pct / 100).groupby(t["exit"].dt.tz_localize(None).dt.to_period("M"))["ret"].sum()
    m = m.reindex(pd.period_range(m.index.min(), m.index.max(), freq="M"), fill_value=0.0)
    eq = (1 + m).cumprod()
    dd = float((eq / eq.cummax() - 1).min())
    yrs = m.groupby(m.index.year).apply(lambda x: float((1 + x).prod() - 1))
    return {
        "trades": int(len(t)),
        "trades_per_month": round(len(t) / len(m), 1),
        "cagr_pct": round(float(eq.iloc[-1] ** (12 / len(m)) - 1) * 100, 2),
        "sharpe": round(float(m.mean() / m.std() * np.sqrt(12)), 2) if m.std() > 0 else None,
        "max_dd_pct": round(dd * 100, 1),
        "years": {str(k): round(v * 100, 1) for k, v in yrs.items()},
        "years_positive": int((yrs > 0).sum()),
        "n_years": int(len(yrs)),
    }


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    data = {}
    for f in sorted((S.OUT / "d").glob("*.pkl")):
        d = pd.read_pickle(f)
        if d is not None and len(d) > 150:
            data[f.stem] = d
    uni = S.universe(data)
    per = {n: collect(data, uni, n) for n in LOOKS}
    single = portfolio(per[60], RISK_SINGLE)
    ens = portfolio(pd.concat(per.values(), ignore_index=True), RISK_ENS)
    switch = bool(
        (ens["sharpe"] or 0) >= (single["sharpe"] or 0)
        and ens["max_dd_pct"] >= single["max_dd_pct"]
        and ens["years_positive"] >= 7
    )
    rep = {"round": 56, "coins": len(data), "single_n60": single, "ensemble": ens, "switch_to_ensemble": switch}
    print(json.dumps(rep, indent=1))
    (OUT / "report.json").write_text(json.dumps(rep, indent=2))
    return rep


if __name__ == "__main__":
    run()
