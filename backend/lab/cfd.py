"""Round 27: intraday rules on gold (XAUUSD), WTI oil, S&P 500 and Nasdaq 100 (HistData M1, free download).

Pre-registered in docs/EXPERIMENTS.md ("Krug 27") BEFORE any of these files were in the repo. No new rules are tuned:
the same 221 configurations already tested on FX / PAXG / BTC-ETH (round 22: opening range breakout, round 23: mentor
models) run unchanged on each market that has data. Each market is judged on its own.

python -m lab.cfd status                  # which markets have files, what is missing
python -m lab.cfd search [--dataset rw]   # train 2022-2023 + validation 2024 only; writes lab/output/cfd_round27*.json
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from typing import Any

import numpy as np

from engine.costs import cost_for
from engine.data import HISTDATA_NAME, Bars, available_years, histdata_dir, load_m1, resample
from engine.simulator import simulate
from engine.stats import benjamini_hochberg, p_value_positive_mean, summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals
from lab import splits
from lab.experiments import ROUND22, ROUND23

MARKETS = ["XAUUSD", "USOIL", "US500", "US100"]
CONFIGS: list[StrategyConfig] = ROUND22 + ROUND23  # 108 + 113 = 221, unchanged
PRIOR_CONFIGS = 2110  # configurations tried in rounds 1-23 (docs/EXPERIMENTS.md): counted as p = 1 in BH
MIN_TRADES = 30
FDR_Q = 0.05
TFS = ["M5", "M15", "H1", "H4", "D", "W"]
RW_SEED = {"XAUUSD": 303, "USOIL": 404, "US500": 505, "US100": 606}
OUT = splits.OUTPUT


def status() -> dict:
    """Which markets have the search years (2022-2024); the test year 2025 stays sealed."""
    try:
        histdata_dir()
        have = {m: available_years(m) for m in MARKETS}
    except FileNotFoundError:
        have = {m: [] for m in MARKETS}
    rows = []
    for m in MARKETS:
        missing = [y for y in splits.SEARCH_YEARS if y not in have[m]]
        rows.append(
            {
                "symbol": m,
                "histdata": HISTDATA_NAME.get(m, m),
                "years": have[m],
                "missing": missing,
                "ready": not missing,
                "files": [f"HISTDATA_COM_ASCII_{HISTDATA_NAME.get(m, m)}_M1{y}.zip" for y in missing],
            }
        )
    res = OUT / "cfd_round27.json"
    return {
        "markets": rows,
        "n_configs": len(CONFIGS),
        "result": json.loads(res.read_text()) if res.exists() else None,
        "label": "NEPOTVRĐENO",
    }


def build(symbol: str, dataset: str) -> Context:
    m1 = load_m1(symbol, splits.SEARCH_YEARS)
    name = symbol
    if dataset == "rw":
        from lab.randomwalk import random_walk_like

        m1 = random_walk_like(m1, RW_SEED[symbol])
        name = f"{symbol}_RW"
    bars = {tf: Bars.from_frame(resample(m1, tf), name, tf) for tf in TFS}
    return Context(bars, cost_for(symbol))


def run(ctxs: dict[str, Context], cfgs: list[StrategyConfig]) -> dict[str, dict[str, dict[str, list[float]]]]:
    out: dict[str, dict[str, dict[str, list[float]]]] = {}
    for cfg in cfgs:
        res: dict[str, dict[str, list[float]]] = {}
        for sym, ctx in ctxs.items():
            b = ctx.bars[cfg.entry_tf]
            per: dict[str, list[float]] = defaultdict(list)
            for t in simulate(b, generate_signals(ctx, cfg), ctx.cost)[0]:
                per[splits.period_of(int(b.t[t.signal.i]))].append(float(t.r))
            if "test" in per:
                raise splits.VaultError("test-period trades leaked into the search")
            res[sym] = dict(per)
        out[cfg.id] = res
    return out


def evaluate(results: dict[str, dict[str, dict[str, list[float]]]], cfgs: list[StrategyConfig]) -> dict[str, Any]:
    """One row per (configuration, market). Pass = train and validation each n >= 30 and mean R > 0, BH-FDR over
    all rows plus every earlier configuration (p = 1), and not suspicious (PF > 2 or win rate > 70 % = bug)."""
    by_id = {c.id: c for c in cfgs}
    rows: list[dict[str, Any]] = []
    for cid, per_sym in results.items():
        for sym, per in per_sym.items():
            cells = {p: summarize(np.array(per.get(p, [])), with_ci=False) for p in ("train", "val")}
            basic = all(cells[p]["n"] >= MIN_TRADES and (cells[p]["mean_r"] or 0) > 0 for p in cells)
            pooled = np.array(per.get("train", []) + per.get("val", []))
            ps = summarize(pooled, with_ci=False)
            rows.append(
                {
                    "id": cid,
                    "symbol": sym,
                    "label": by_id[cid].label if cid in by_id else cid,
                    "cells": cells,
                    "pooled": ps,
                    "basic_pass": basic,
                    "p": p_value_positive_mean(pooled) if len(pooled) else 1.0,
                    "suspicious": bool((ps["pf"] or 0) > 2 or (ps["win"] or 0) > 0.7),
                }
            )
    pvals = [r["p"] for r in rows] + [1.0] * PRIOR_CONFIGS
    reject, adj = benjamini_hochberg(pvals, FDR_Q)
    for r, rej, a in zip(rows, reject[: len(rows)], adj[: len(rows)], strict=True):
        r["p_bh"] = float(a)
        r["passes"] = bool(r["basic_pass"] and rej and not r["suspicious"])
    rows.sort(key=lambda r: (not r["passes"], -(r["pooled"]["mean_r"] or -9)))
    per_market = {
        s: {
            "rows": sum(1 for r in rows if r["symbol"] == s),
            "basic_pass": sum(1 for r in rows if r["symbol"] == s and r["basic_pass"]),
            "pass": sum(1 for r in rows if r["symbol"] == s and r["passes"]),
        }
        for s in sorted({r["symbol"] for r in rows})
    }
    return {"n_rows": len(rows), "n_pass": sum(r["passes"] for r in rows), "per_market": per_market, "top": rows[:20]}


def search(dataset: str = "real", cfgs: list[StrategyConfig] | None = None, workers: int = 1) -> dict[str, Any]:
    cfgs = cfgs or CONFIGS
    ready = [r["symbol"] for r in status()["markets"] if r["ready"]]
    if not ready:
        return {
            "dataset": dataset,
            "markets": [],
            "message": "nema podataka: dodaj HistData M1 datoteke (python -m lab.cfd status)",
        }
    ctxs = {s: build(s, dataset) for s in ready}
    if workers > 1:
        from lab.run import run_configs  # same simulator, process pool

        results = run_configs(ctxs, cfgs, workers)
        for per_sym in results.values():
            if any("test" in per for per in per_sym.values()):
                raise splits.VaultError("test-period trades leaked into the search")
    else:
        results = run(ctxs, cfgs)
    ev = evaluate(results, cfgs)
    out = {"dataset": dataset, "markets": ready, "n_configs": len(cfgs), **ev}
    name = "cfd_round27.json" if dataset == "real" else f"cfd_round27_{dataset}.json"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(out, indent=1, default=float))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["status", "search"])
    ap.add_argument("--dataset", default="real", choices=["real", "rw"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.cmd == "status":
        for r in status()["markets"]:
            print(f"{r['symbol']:7s} {'spremno' if r['ready'] else 'nedostaje: ' + ', '.join(r['files'])}")
        return
    out = search(a.dataset, workers=a.workers)
    print(json.dumps({k: v for k, v in out.items() if k != "top"}, indent=1, default=float))


if __name__ == "__main__":
    main()
