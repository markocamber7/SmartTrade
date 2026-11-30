"""Crypto lab (Binance M5 with taker-buy volume). Own time split and a sealed test period.

python -m lab.crypto search --round 6 [--dataset real]
python -m lab.crypto evaluate --through 6
python -m lab.crypto test --ids a,b,c --reason "..."
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import pickle
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import CRYPTO_COST
from engine.data import Bars, resample
from engine.simulator import simulate
from engine.stats import benjamini_hochberg, p_value_positive_mean, summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, _detect_key, generate_signals
from lab.experiments import ROUNDS, all_configs_through

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "crypto"
OUT = Path(__file__).resolve().parent / "output"
CACHE = OUT / "cache"
SYMBOLS = ["BTCUSDT", "ETHUSDT"]
TFS = ["M5", "M15", "H1", "H4", "D", "W"]
TRAIN = (pd.Timestamp("2020-01-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC"))
VAL = (pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2025-01-01", tz="UTC"))
TEST_START = pd.Timestamp("2025-01-01", tz="UTC")
VAULT = OUT / "crypto_test_unsealed.json"
MIN_TRADES = 30


def load_m5(sym: str, until: pd.Timestamp | None) -> pd.DataFrame:
    df = pd.read_csv(RAW / f"{sym}_M5.csv.gz")
    df.index = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df = df[~df.index.duplicated()].sort_index()
    if until is not None:
        df = df[df.index < until]
    out = pd.DataFrame({c: np.log(df[c].astype(float)) for c in ("open", "high", "low", "close")}, index=df.index)
    out["volume"] = df["volume"].astype(float)
    out["buy_volume"] = df["buy_volume"].astype(float)
    return out[out["volume"] > 0]


def build(test: bool = False) -> dict[str, Context]:
    if test and not VAULT.exists():
        raise RuntimeError("crypto test period is sealed")
    ctxs = {}
    for sym in SYMBOLS:
        m5 = load_m5(sym, None if test else TEST_START)
        if test:
            m5 = m5[m5.index >= TEST_START - pd.Timedelta(days=400)]  # warm-up only
        bars = {}
        for tf in TFS:
            df = resample(m5, tf) if tf != "M5" else m5.assign(close_time=m5.index + pd.Timedelta(minutes=5))
            bars[tf] = Bars.from_frame(df, sym, tf)
        ctxs[sym] = Context(bars, CRYPTO_COST)
    ctxs["BTCUSDT"].peer, ctxs["ETHUSDT"].peer = ctxs["ETHUSDT"], ctxs["BTCUSDT"]
    return ctxs


def period(ts: int) -> str:
    t = pd.Timestamp(ts, unit="s", tz="UTC")
    if TRAIN[0] <= t < TRAIN[1]:
        return "train"
    if VAL[0] <= t < VAL[1]:
        return "val"
    if t >= TEST_START:
        return "test"
    return "other"


_CTX: dict[str, Context] = {}


def _group(cfgs: list[StrategyConfig]):
    out = []
    for cfg in cfgs:
        res = {}
        for sym, ctx in _CTX.items():
            b = ctx.bars[cfg.entry_tf]
            trades, _ = simulate(b, generate_signals(ctx, cfg), ctx.cost)
            per: dict[str, list[float]] = defaultdict(list)
            for t in trades:
                per[period(int(b.t[t.signal.i]))].append(t.r)
            res[sym] = dict(per)
        out.append((cfg.id, res))
    return out


def search(rnd: int, workers: int = 4) -> None:
    global _CTX
    _CTX = build(False)
    groups: dict = defaultdict(list)
    for c in ROUNDS[rnd]:
        groups[_detect_key(c)].append(c)
    res = {}
    with mp.get_context("fork").Pool(workers) as pool:
        for chunk in pool.imap_unordered(_group, list(groups.values())):
            res.update(dict(chunk))
    for r in res.values():
        for per in r.values():
            assert "test" not in per, "test leak"
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"crypto_round{rnd}_r.pkl").write_bytes(pickle.dumps(res))
    print(f"crypto round {rnd}: {len(res)} configs")


def evaluate(through: int, n_total: int) -> dict[str, Any]:
    rs: dict = {}
    for rnd in sorted(ROUNDS):
        pth = CACHE / f"crypto_round{rnd}_r.pkl"
        if rnd <= through and pth.exists():
            rs.update(pickle.loads(pth.read_bytes()))
    cfgs = {c.id: c for c in all_configs_through(through)}
    rows: list[dict[str, Any]] = []
    for cid, res in rs.items():
        cells: dict[str, Any] = {}
        basic = True
        for sym in SYMBOLS:
            for per in ("train", "val"):
                sm = summarize(np.array(res[sym].get(per, [])), with_ci=False)
                cells[f"{sym}/{per}"] = sm
                if sm["n"] < MIN_TRADES or (sm["mean_r"] or 0) <= 0:
                    basic = False
        pooled = np.concatenate([np.array(res[s].get(p, [])) for s in SYMBOLS for p in ("train", "val")])
        rows.append(
            {
                "id": cid,
                "label": cfgs[cid].label,
                "basic_pass": basic,
                "pooled": summarize(pooled),
                "p": p_value_positive_mean(pooled) if len(pooled) else 1.0,
                "cells": cells,
            }
        )
    # FDR over ALL configurations tried so far (FX + crypto): pad with p=1 for the FX ones (they all failed)
    ps = [r["p"] for r in rows] + [1.0] * max(0, n_total - len(rows))
    rej, adj = benjamini_hochberg(ps, 0.05)
    for r, a, j in zip(rows, adj[: len(rows)], rej[: len(rows)], strict=True):
        r["p_bh"], r["passes"] = float(a), bool(r["basic_pass"] and j)
    rows.sort(key=lambda r: (not r["passes"], -(r["pooled"]["ci"][0] if r["pooled"]["ci"][0] is not None else -9)))
    out = {
        "n_crypto": len(rows),
        "n_total": n_total,
        "n_basic": sum(r["basic_pass"] for r in rows),
        "n_pass": sum(r["passes"] for r in rows),
        "rows": rows,
    }
    (OUT / f"eval_crypto_through{through}.json").write_text(json.dumps(out, indent=1))
    return out


def test(ids: list[str], reason: str) -> None:
    global _CTX
    if VAULT.exists():
        raise RuntimeError("crypto test already opened")
    if not 1 <= len(ids) <= 3:
        raise RuntimeError("1-3 candidates")
    VAULT.write_text(json.dumps({"opened_at": datetime.now(UTC).isoformat(), "candidates": ids, "reason": reason}))
    _CTX = build(True)
    cfgs = {c.id: c for c in all_configs_through(max(ROUNDS))}
    res = dict(_group([cfgs[i] for i in ids]))
    out: dict[str, Any] = {}
    for cid in ids:
        cells = {s: summarize(np.array(res[cid][s].get("test", []))) for s in SYMBOLS}
        pooled = np.concatenate([np.array(res[cid][s].get("test", [])) for s in SYMBOLS])
        p = p_value_positive_mean(pooled) if len(pooled) else 1.0
        ok = all(cells[s]["n"] >= MIN_TRADES and (cells[s]["mean_r"] or 0) > 0 for s in SYMBOLS) and p < 0.05 / len(ids)
        out[cid] = {
            "label": cfgs[cid].label,
            "cells": cells,
            "pooled": summarize(pooled),
            "p": p,
            "passes_test": ok,
            "r": {s: res[cid][s].get("test", []) for s in SYMBOLS},
        }
        print(cid, cfgs[cid].label, "PASS" if ok else "FAIL", out[cid]["pooled"]["n"], out[cid]["pooled"]["mean_r"], p)
    (OUT / "crypto_test_results.json").write_text(json.dumps(out, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--round", type=int, required=True)
    s.add_argument("--workers", type=int, default=4)
    e = sub.add_parser("evaluate")
    e.add_argument("--through", type=int, required=True)
    t = sub.add_parser("test")
    t.add_argument("--ids", required=True)
    t.add_argument("--reason", required=True)
    a = ap.parse_args()
    if a.cmd == "search":
        search(a.round, a.workers)
    elif a.cmd == "evaluate":
        out = evaluate(a.through, len(all_configs_through(a.through)))
        print(
            f"crypto: {out['n_crypto']} configs (FDR over {out['n_total']}), "
            f"basic {out['n_basic']}, pass {out['n_pass']}"
        )
        for r in out["rows"][:12]:
            ps = r["pooled"]
            print(
                f"  {'PASS' if r['passes'] else '    '} {'B' if r['basic_pass'] else ' '} {r['label'][:100]:100s} "
                f"n={ps['n']:5d} m={ps['mean_r'] or 0:+.3f} CI=[{ps['ci'][0] or 0:+.3f},{ps['ci'][1] or 0:+.3f}] "
                f"p={r['p']:.4f} pBH={r['p_bh']:.3f}"
            )
    else:
        test(a.ids.split(","), a.reason)


if __name__ == "__main__":
    main()
