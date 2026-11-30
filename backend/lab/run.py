"""Backtest lab CLI.

python -m lab.run search --round 1 --dataset real     # train + validation only (2022-2024)
python -m lab.run search --round 1 --dataset rw       # same pipeline on random walks (with costs)
python -m lab.run search --round 1 --dataset rw0      # random walks without costs (raw false-discovery rate)
python -m lab.run evaluate --through 1 --dataset real
python -m lab.run test --ids a,b,c --reason "..."     # opens the 2025 test year ONCE
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import pickle
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from engine.costs import ZERO_COST, cost_for
from engine.data import Bars, load_m1, resample
from engine.simulator import simulate
from engine.stats import benjamini_hochberg, p_value_positive_mean, summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, _detect_key, generate_signals
from lab import splits
from lab.experiments import ROUNDS, all_configs_through
from lab.randomwalk import random_walk_like

SYMBOLS = ["EURUSD", "GBPUSD"]
TFS = ["M5", "M15", "H1", "H4", "D", "W"]
OUT = splits.OUTPUT
CACHE = OUT / "cache"
RW_SEEDS = {"EURUSD": 101, "GBPUSD": 202}

MIN_TRADES = 30
FDR_Q = 0.05


def build_contexts(dataset: str, years: list[int]) -> dict[str, Context]:
    ctxs: dict[str, Context] = {}
    for sym in SYMBOLS:
        m1 = load_m1(sym, years)
        name = sym
        if dataset in ("rw", "rw0"):
            m1 = random_walk_like(m1, RW_SEEDS[sym])
            name = f"{sym}_RW"
        bars = {tf: Bars.from_frame(resample(m1, tf), name, tf) for tf in TFS}
        ctxs[sym] = Context(bars, ZERO_COST if dataset == "rw0" else cost_for(sym))
    ctxs["EURUSD"].peer, ctxs["GBPUSD"].peer = ctxs["GBPUSD"], ctxs["EURUSD"]
    return ctxs


_CTX: dict[str, Context] = {}


def _run_group(cfgs: list[StrategyConfig]) -> list[tuple[str, dict[str, dict[str, list[float]]]]]:
    out = []
    for cfg in cfgs:
        res: dict[str, dict[str, list[float]]] = {}
        for sym, ctx in _CTX.items():
            sigs = generate_signals(ctx, cfg)
            trades, _ = simulate(ctx.bars[cfg.entry_tf], sigs, ctx.cost)
            per: dict[str, list[float]] = defaultdict(list)
            bt = ctx.bars[cfg.entry_tf].t
            for t in trades:
                per[splits.period_of(int(bt[t.signal.i]))].append(t.r)
            res[sym] = dict(per)
        out.append((cfg.id, res))
    return out


def run_configs(ctxs: dict[str, Context], cfgs: list[StrategyConfig], workers: int = 4) -> dict[str, dict]:
    global _CTX
    _CTX = ctxs
    groups: dict[tuple, list[StrategyConfig]] = defaultdict(list)
    for c in cfgs:
        groups[_detect_key(c)].append(c)
    # biggest groups first for load balance
    tasks = sorted(groups.values(), key=len, reverse=True)
    results: dict[str, dict] = {}
    t0 = time.time()
    with mp.get_context("fork").Pool(workers) as pool:
        for k, chunk in enumerate(pool.imap_unordered(_run_group, tasks)):
            for cid, res in chunk:
                results[cid] = res
            if k % 10 == 0:
                print(f"  {len(results)}/{len(cfgs)} configs, {time.time() - t0:.0f}s", flush=True)
    return results


def _r_path(dataset: str, rnd: int) -> Path:
    return CACHE / f"{dataset}_round{rnd}_r.pkl"


def cmd_search(rnd: int, dataset: str, workers: int) -> None:
    cfgs = ROUNDS[rnd]
    print(f"round {rnd}: {len(cfgs)} configs on {dataset} (train+val only, years {splits.SEARCH_YEARS})")
    ctxs = build_contexts(dataset, splits.SEARCH_YEARS)
    results = run_configs(ctxs, cfgs, workers)
    for sym_res in results.values():
        for per in sym_res.values():
            if "test" in per:
                raise splits.VaultError("test-period trades leaked into the search")
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(_r_path(dataset, rnd), "wb") as f:
        pickle.dump(results, f)
    summary = {}
    by_id = {c.id: c for c in cfgs}
    for cid, sym_res in results.items():
        cells = {
            f"{sym}/{p}": summarize(np.array(sym_res[sym].get(p, [])), with_ci=False)
            for sym in SYMBOLS
            for p in ("train", "val")
        }
        summary[cid] = {
            "label": by_id[cid].label,
            "family": by_id[cid].family,
            "params": by_id[cid].params,
            "cells": cells,
        }
    (OUT / f"{dataset}_round{rnd}.json").write_text(json.dumps(summary, indent=1))
    print(f"saved {len(summary)} configs -> lab/output/{dataset}_round{rnd}.json")


def evaluate(dataset: str, through: int) -> dict:
    cfgs = all_configs_through(through)
    rs: dict[str, dict] = {}
    for rnd_no in sorted(ROUNDS):
        if rnd_no <= through and _r_path(dataset, rnd_no).exists():
            rs.update(pickle.loads(_r_path(dataset, rnd_no).read_bytes()))
    rows: list[dict[str, Any]] = []
    for c in cfgs:
        if c.id not in rs:
            continue
        res = rs[c.id]
        cells = {}
        basic = True
        for sym in SYMBOLS:
            for p in ("train", "val"):
                arr = np.array(res[sym].get(p, []))
                s = summarize(arr, with_ci=False)
                cells[f"{sym}/{p}"] = s
                if s["n"] < MIN_TRADES or (s["mean_r"] or 0) <= 0:
                    basic = False
        pooled = np.concatenate([np.array(res[sym].get(p, [])) for sym in SYMBOLS for p in ("train", "val")])
        ps = summarize(pooled, with_ci=False)
        se = float(np.std(pooled, ddof=1) / np.sqrt(len(pooled))) if len(pooled) > 1 else float("inf")
        ps["lcb_normal"] = (ps["mean_r"] - 1.96 * se) if ps["n"] else -9.0
        rows.append(
            {
                "id": c.id,
                "label": c.label,
                "family": c.family,
                "basic_pass": basic,
                "pooled": ps,
                "p": p_value_positive_mean(pooled) if len(pooled) else 1.0,
                "cells": cells,
                "suspicious": bool((ps["pf"] or 0) > 2 or (ps["win"] or 0) > 0.7),
            }
        )
    reject, adj = benjamini_hochberg([r["p"] for r in rows], FDR_Q)
    m = len(rows)
    for r, rej, a in zip(rows, reject, adj, strict=True):
        r["p_bh"] = float(a)
        r["p_bonf"] = min(1.0, r["p"] * m)
        r["passes"] = bool(r["basic_pass"] and rej)
    rows.sort(key=lambda r: (not r["passes"], -r["pooled"]["lcb_normal"]))
    from lab.experiments import ICT_USER

    for r in rows[:40] + [r for r in rows[40:] if r["id"] == ICT_USER.id]:  # bootstrap CIs for reported rows
        pooled = np.concatenate([np.array(rs[r["id"]][sym].get(p, [])) for sym in SYMBOLS for p in ("train", "val")])
        r["pooled"]["ci"] = list(summarize(pooled)["ci"])
    out: dict[str, Any] = {
        "dataset": dataset,
        "through_round": through,
        "n_configs": m,
        "n_basic_pass": sum(r["basic_pass"] for r in rows),
        "n_pass": sum(r["passes"] for r in rows),
        "rows": rows,
    }
    (OUT / f"eval_{dataset}_through{through}.json").write_text(json.dumps(out, indent=1))
    return out


def cmd_evaluate(dataset: str, through: int) -> None:
    out = evaluate(dataset, through)
    print(f"{dataset}: {out['n_configs']} configs, basic pass {out['n_basic_pass']}, pass after BH-FDR {out['n_pass']}")
    for r in out["rows"][:15]:
        ps = r["pooled"]
        print(
            f"  {'PASS' if r['passes'] else '    '} {'B' if r['basic_pass'] else ' '} {r['label'][:90]:90s} "
            f"n={ps['n']:5d} mean={ps['mean_r'] or 0:+.3f} "
            f"CI=[{ps['ci'][0] or 0:+.3f},{ps['ci'][1] or 0:+.3f}] p={r['p']:.4f} "
            f"pBH={r['p_bh']:.3f}"
        )


def _test_eval(ctxs: dict[str, Context], cfgs: list[StrategyConfig], period: str) -> dict[str, Any]:
    global _CTX
    _CTX = ctxs
    res = dict(_run_group(cfgs))
    out: dict[str, Any] = {}
    for c in cfgs:
        cells = {sym: summarize(np.array(res[c.id][sym].get(period, []))) for sym in SYMBOLS}
        pooled = np.concatenate([np.array(res[c.id][sym].get(period, [])) for sym in SYMBOLS])
        ps = summarize(pooled)
        p = p_value_positive_mean(pooled) if len(pooled) else 1.0
        passed = all(cells[s]["n"] >= MIN_TRADES and (cells[s]["mean_r"] or 0) > 0 for s in SYMBOLS) and p < 0.05 / len(
            cfgs
        )
        out[c.id] = {
            "label": c.label,
            "cells": cells,
            "pooled": ps,
            "p": p,
            "passes_test": passed,
            "r": {s: res[c.id][s].get(period, []) for s in SYMBOLS},
        }
    return out


def cmd_test(ids: list[str], reason: str, dry_run: bool = False) -> None:
    by_id = {c.id: c for c in all_configs_through(max(ROUNDS))}
    cfgs = [by_id[i] for i in ids]
    if dry_run:  # exercise the exact code path on the validation year (already seen) — no vault access
        out = _test_eval(build_contexts("real", splits.SEARCH_YEARS), cfgs, "val")
        print("dry run on validation year OK:", {k: (v["pooled"]["n"], v["passes_test"]) for k, v in out.items()})
        return
    splits.unseal_test(ids, reason)  # raises if already opened
    out = _test_eval(build_contexts("real", splits.TEST_YEARS), cfgs, "test")
    (OUT / "test_results.json").write_text(json.dumps(out, indent=1))
    for cid, o in out.items():
        print(cid, o["label"], "PASS" if o["passes_test"] else "FAIL", o["pooled"]["n"], o["pooled"]["mean_r"], o["p"])


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--round", type=int, required=True)
    s.add_argument("--dataset", default="real", choices=["real", "rw", "rw0"])
    s.add_argument("--workers", type=int, default=4)
    e = sub.add_parser("evaluate")
    e.add_argument("--through", type=int, required=True)
    e.add_argument("--dataset", default="real", choices=["real", "rw", "rw0"])
    t = sub.add_parser("test")
    t.add_argument("--ids", required=True)
    t.add_argument("--reason", required=True)
    t.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "search":
        cmd_search(a.round, a.dataset, a.workers)
    elif a.cmd == "evaluate":
        cmd_evaluate(a.dataset, a.through)
    else:
        cmd_test(a.ids.split(","), a.reason, a.dry_run)


if __name__ == "__main__":
    main()
