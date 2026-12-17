"""Round 33: the locked crypto daily trend rule on 14 new markets with long FRED histories (docs/EXPERIMENTS.md).

python -m lab.trend_d [--dataset real|rw]     # writes lab/output/trend_d_r33[_rw].json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import CostModel
from engine.data import Bars
from engine.simulator import simulate
from engine.stats import summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals
from lab import splits

RULE = StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D"))  # = crypto trend, unchanged
RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "trend"
FX = ["DEXUSEU", "DEXUSUK", "DEXJPUS", "DEXCAUS", "DEXSZUS", "DEXUSAL", "DEXUSNZ", "DEXNOUS", "DEXSDUS"]
INDEX = ["NASDAQCOM", "NIKKEI225"]
ENERGY = ["DCOILWTICO", "DCOILBRENTEU", "DHHNGSP"]
COST = {
    **{s: CostModel(spread=0.0003, slippage=0.00005, pip=1e-4) for s in FX},  # 0.04 % per round trip
    **{s: CostModel(spread=0.0007, slippage=0.0001, pip=1e-4) for s in INDEX},  # 0.09 %
    **{s: CostModel(spread=0.0016, slippage=0.0002, pip=1e-4) for s in ENERGY},  # 0.20 %
}
POST = pd.Timestamp("2012-01-01", tz="UTC").timestamp()


def load(name: str, dataset: str, seed: int) -> pd.DataFrame:
    df = pd.read_csv(RAW / f"{name}.csv")
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df[df["close"] > 0].dropna()
    lc = np.log(df["close"].to_numpy(float))
    if dataset == "rw":  # same daily moves in random order: same volatility, no trend
        r = np.diff(lc)
        lc = np.r_[lc[0], lc[0] + np.cumsum(np.random.default_rng(seed).permutation(r))]
    idx = pd.to_datetime(df["date"]).dt.tz_localize("UTC")
    out = pd.DataFrame({"open": lc, "high": lc, "low": lc, "close": lc}, index=pd.DatetimeIndex(idx))
    out["close_time"] = out.index + pd.Timedelta(days=1)
    return out


def run(dataset: str = "real") -> dict[str, Any]:
    per: dict[str, Any] = {}
    rows: list[tuple[str, int, float]] = []
    for k, name in enumerate(FX + INDEX + ENERGY):
        df = load(name, dataset, 3300 + k)
        ctx = Context({"D": Bars.from_frame(df, name, "D")}, COST[name])
        b = ctx.bars["D"]
        trades, _ = simulate(b, generate_signals(ctx, RULE), ctx.cost)
        rs = [(int(b.t[t.signal.i]), float(t.r)) for t in trades]
        rows += [(name, t, r) for t, r in rs]
        per[name] = {
            "from": str(df.index[0].date()),
            "to": str(df.index[-1].date()),
            "all": summarize(np.array([r for _, r in rs]), with_ci=False),
            "post_2012": summarize(np.array([r for t, r in rs if t >= POST]), with_ci=False),
        }
    allr = np.array([r for _, _, r in rows])
    post = np.array([r for _, t, r in rows if t >= POST])
    dec: dict[str, Any] = {}
    for _, t, r in rows:
        dec.setdefault(f"{pd.Timestamp(t, unit='s').year // 10 * 10}-e", []).append(r)
    s_all, s_post = summarize(allr, with_ci=False), summarize(post, with_ci=False)
    ok = (
        s_all["n"] >= 100
        and (s_all["mean_r"] or 0) > 0
        and (s_all.get("p") or 1) < 0.05
        and (s_post["mean_r"] or 0) > 0
        and not ((s_all.get("pf") or 0) > 2 or (s_all.get("win") or 0) > 0.7)
    )
    out = {
        "round": 33,
        "dataset": dataset,
        "rule": RULE.label,
        "per_market": per,
        "pooled": s_all,
        "post_2012": s_post,
        "by_decade": {k: summarize(np.array(v), with_ci=False) for k, v in sorted(dec.items())},
        "pass": bool(ok),
        "label": "NEPOTVRĐENO",
    }
    name = "trend_d_r33" + ("" if dataset == "real" else "_rw") + ".json"
    (splits.OUTPUT / name).write_text(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="real", choices=["real", "rw"])
    res = run(ap.parse_args().dataset)
    for k, v in res["per_market"].items():
        a, p = v["all"], v["post_2012"]
        print(
            f"{k:13s} {v['from']} n={a['n']:4d} R={a['mean_r']} win={a.get('win')} | 2012+ n={p['n']} R={p['mean_r']}"
        )
    print("POOLED", res["pooled"])
    print("POST2012", res["post_2012"])
    for k, v in res["by_decade"].items():
        print(" ", k, v["n"], v["mean_r"])
    print("PASS", res["pass"])


if __name__ == "__main__":
    main()
