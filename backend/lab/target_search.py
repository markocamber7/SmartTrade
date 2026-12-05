"""Random search for Marko's targets (>= 5 trades/week, win >= 60 %, RR >= 1:2) with an honest null control.

    python -m lab.target_search --n 600 --dataset real|rw0

Stage 1 (train 2022-23 only): keep configs meeting ALL targets. Stage 2: hits must repeat on validation 2024.
The same sampler on a random walk (rw0, no costs) measures how many "hits" appear by pure chance.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import random
from typing import Any

import numpy as np

from engine.simulator import simulate
from engine.strategies.registry import StrategyConfig, generate_signals
from lab import splits
from lab.run import OUT, build_contexts

SPACE: dict[str, dict[str, list[Any]]] = {
    "ict_marko_v31": dict(
        tf=["M5", "M15"],
        session=["zg", "all", "zg_am", "zg_ny"],
        be=[False, True],
        clean=[False, True],
        liq=["ltf", "H1"],
        zone_mode=["inside", "recent"],
        cisd_window=[3, 6, 12, 24],
        smt=[True, False],
        narrative=[True, False],
        exit=["rr2", "rr2.5", "rr3"],
        tp=["fixed"],
    ),
    "ict_marko": dict(
        tf=["M5", "M15"],
        zones=["all", "dw", "h4h1", "h4", "h1"],
        session=["zg", "all", "zg_am", "zg_ny"],
        be=[False, True],
        exit=["rr2", "rr2.5", "rr3"],
        tp=["fixed"],
        smt=[True, False],
        sweep_rule=["none", "close_back", "shallow", "no_close_beyond", "strict"],
    ),
    "sweep_cisd": dict(
        tf=["M5", "M15"],
        htf=["none", "H1", "H4"],
        session=["zg", "all", "london", "ny_am"],
        exit=["rr2", "rr2.5", "rr3"],
        be=[False, True],
        entry=["market", "limit"],
    ),
    "fvg_trend": dict(
        tf=["M5", "M15"],
        htf=["H1", "H4"],
        session=["zg", "all", "london", "ny_am"],
        exit=["rr2", "rr2.5", "rr3"],
        be=[False, True],
        min_zone=[0.0, 0.5],
    ),
    "pdhl_sweep": dict(
        tf=["M5", "M15"],
        htf=["none", "H4"],
        session=["zg", "ny_am", "all"],
        exit=["rr2", "rr3"],
        be=[False, True],
        entry=["market", "limit"],
    ),
    "asia_sweep": dict(
        tf=["M5", "M15"], htf=["none", "H4"], session=["london", "zg"], exit=["rr2", "rr3"], be=[False, True]
    ),
    "silver_bullet": dict(
        tf=["M5"], htf=["none", "H1"], window=["sb_am", "sb_all"], exit=["rr2", "rr3"], be=[False, True]
    ),
    "turtle_soup": dict(tf=["M5", "M15", "H1"], session=["zg", "all"], exit=["rr2", "rr3"], be=[False, True]),
    "orb": dict(tf=["M5", "M15"], range_min=[15, 30, 60], exit=["rr2", "rr3"], be=[False, True]),
    "bollinger": dict(
        tf=["M5", "M15", "H1"], z=[2.0, 2.5, 3.0], session=["zg", "all"], exit=["rr2", "rr3"], be=[False]
    ),
}
TARGET_PER_WEEK, TARGET_WIN, WEEKS_TRAIN, WEEKS_VAL = 5.0, 0.60, 104.0, 52.0
_CTX: dict = {}


def sample(n: int, seed: int = 2026) -> list[StrategyConfig]:
    rnd = random.Random(seed)
    fams = list(SPACE)
    out: list[StrategyConfig] = []
    seen: set[str] = set()
    while len(out) < n:
        f = rnd.choice(fams)
        p = {k: rnd.choice(v) for k, v in SPACE[f].items()}
        c = StrategyConfig(f, p)
        if c.id not in seen:
            seen.add(c.id)
            out.append(c)
    return out


def _eval(cfg: StrategyConfig) -> dict:
    per: dict[str, list[float]] = {"train": [], "val": []}
    for ctx in _CTX.values():
        b = ctx.bars[cfg.entry_tf]
        for t in simulate(b, generate_signals(ctx, cfg), ctx.cost)[0]:
            p = splits.period_of(int(b.t[t.signal.i]))
            if p in per:
                per[p].append(t.r)
    res: dict[str, Any] = {"id": cfg.id, "label": cfg.label}
    for p, w in (("train", WEEKS_TRAIN), ("val", WEEKS_VAL)):
        r = np.array(per[p])
        res[p] = {
            "n": len(r),
            "per_week": len(r) / w,
            "win": float(np.mean(r > 0)) if len(r) else 0.0,
            "mean_r": float(r.mean()) if len(r) else 0.0,
        }
    return res


def hit(m: dict) -> bool:
    return m["per_week"] >= TARGET_PER_WEEK and m["win"] >= TARGET_WIN and m["mean_r"] > 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--dataset", default="real")
    a = ap.parse_args()
    global _CTX
    _CTX = build_contexts(a.dataset, splits.SEARCH_YEARS)
    cfgs = sample(a.n)
    with mp.get_context("fork").Pool(4) as pool:
        rows = list(pool.imap_unordered(_eval, cfgs, chunksize=4))
    s1 = [r for r in rows if hit(r["train"])]
    s2 = [r for r in s1 if hit(r["val"])]
    best_win_rr2 = max(rows, key=lambda r: r["train"]["win"] if r["train"]["n"] >= 100 else 0)
    out = {
        "dataset": a.dataset,
        "n_configs": len(rows),
        "stage1_hits_train": len(s1),
        "stage2_hits_val": len(s2),
        "max_per_week_train": max(r["train"]["per_week"] for r in rows),
        "max_win_train_n100": best_win_rr2["train"],
        "best_win_label": best_win_rr2["label"],
        "positive_train": sum(1 for r in rows if r["train"]["mean_r"] > 0 and r["train"]["n"] >= 30),
        "stage1": s1,
        "stage2": s2,
    }
    (OUT / f"target_search_{a.dataset}.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k not in ("stage1", "stage2")}, indent=1))


if __name__ == "__main__":
    main()
