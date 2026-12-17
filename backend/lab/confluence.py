"""Round 32: confluence of all strategies (pre-registered in docs/EXPERIMENTS.md, "Krug 32").

A trade is taken when model A signals direction d, at least one OTHER model signalled the same direction within the
last 60 minutes, and A's decision bar closes inside a killzone (Zagreb 08-11 / 13-16). The trade is A's own trade.

python -m lab.confluence [--dataset real|rw]     # writes lab/output/confluence_r32[_rw].json
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

import numpy as np
import pandas as pd

from engine.simulator import simulate
from engine.strategies.families import v4_killzone_end
from engine.strategies.registry import StrategyConfig, generate_signals
from lab import splits
from lab.marko_v4 import TRAIN_SHARE, build, build_crypto, passes, stats

WINDOW_S = 3600


def models() -> dict[str, StrategyConfig]:
    from app.services import backtest_lab as BL

    return {f: BL.to_config(f, {}) for f in BL.FAMILIES}


def model_signals(ctx, cfg: StrategyConfig) -> list[tuple[int, int, float | None]]:
    """(decision close time, direction, R of the filled trade or None) for every signal of one model."""
    if cfg.entry_tf not in ctx.bars:
        return []
    b = ctx.bars[cfg.entry_tf]
    try:
        sigs = generate_signals(ctx, cfg)
    except Exception:  # noqa: BLE001 - a model that cannot run on this market simply gives no signals
        return []
    _, outs = simulate(b, sigs, ctx.cost)
    out = []
    for o in outs:
        if o.signal is None:
            continue
        r = float(o.trade.r) if o.trade is not None and o.status == "closed" else None
        out.append((int(b.ct[o.signal.i]), int(o.signal.direction), r))
    return out


def zg_hour(t: int) -> float:
    z = pd.Timestamp(t, unit="s", tz="UTC").tz_convert("Europe/Zagreb")
    return z.hour + z.minute / 60.0


def confluence(per_model: dict[str, list[tuple[int, int, float | None]]]) -> list[dict]:
    ev = sorted((t, d, m, r) for m, xs in per_model.items() for t, d, r in xs)
    times = np.array([e[0] for e in ev], dtype=np.int64)
    taken: list[dict] = []
    used_hours: set[int] = set()
    for t, d, m, r in ev:
        if r is None or v4_killzone_end("ldn_ny", zg_hour(t)) is None or t // 3600 in used_hours:
            continue
        lo = int(np.searchsorted(times, t - WINDOW_S, side="left"))
        hi = int(np.searchsorted(times, t, side="right"))
        others = {e[2] for e in ev[lo:hi] if e[1] == d and e[2] != m}
        if not others:
            continue
        used_hours.add(t // 3600)
        taken.append({"time": t, "direction": d, "model": m, "with": sorted(others), "r": round(r, 4)})
    return taken


def run(dataset: str = "real") -> dict[str, Any]:
    t0 = time.time()
    ctxs = build(dataset)
    ctxs.update(build_crypto(dataset))
    cfgs = models()
    per_market: dict[str, Any] = {}
    solo: dict[str, list[float]] = {m: [] for m in cfgs}
    all_is: list[float] = []
    all_oos: list[float] = []
    for sym, ctx in ctxs.items():
        pm = {m: model_signals(ctx, c) for m, c in cfgs.items()}
        b = ctx.bars["M5"]
        cut = int(b.t[0] + TRAIN_SHARE * (b.t[-1] - b.t[0]))
        for m, xs in pm.items():
            solo[m] += [r for t, _, r in xs if r is not None and t >= cut]
        tr = confluence(pm)
        is_r = [x["r"] for x in tr if x["time"] < cut]
        oos_r = [x["r"] for x in tr if x["time"] >= cut]
        all_is += is_r
        all_oos += oos_r
        per_market[sym] = {
            "signals": {m: len(xs) for m, xs in pm.items()},
            "in_sample": stats(is_r),
            "out_of_sample": stats(oos_r),
            "by_model": {
                m: stats([x["r"] for x in tr if x["model"] == m]) for m in cfgs if any(x["model"] == m for x in tr)
            },
            "trades": tr,
        }
        print(sym, len(tr), round(time.time() - t0), flush=True)
    s_is, s_oos = stats(all_is), stats(all_oos)
    out = {
        "round": 32,
        "dataset": dataset,
        "models": {m: c.params for m, c in cfgs.items()},
        "per_market": per_market,
        "pooled": {"in_sample": s_is, "out_of_sample": s_oos, "n_total": s_is["n"] + s_oos["n"]},
        "pass": bool((s_is["mean_r"] or 0) > 0 and passes(s_oos)),
        "solo_oos": {m: stats(v) for m, v in solo.items()},
        "seconds": round(time.time() - t0, 1),
        "label": "NEPOTVRĐENO",
    }
    name = "confluence_r32" + ("" if dataset == "real" else "_rw") + ".json"
    (splits.OUTPUT / name).write_text(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="real", choices=["real", "rw"])
    res = run(ap.parse_args().dataset)
    for sym, r in res["per_market"].items():
        i, o = r["in_sample"], r["out_of_sample"]
        print(f"{sym}: IS n={i['n']} R={i['mean_r']} | OOS n={o['n']} R={o['mean_r']} p={o.get('p')}")
    print("POOLED", res["pooled"], "PASS", res["pass"])
    for m, s in res["solo_oos"].items():
        print(f"  solo OOS {m}: n={s['n']} R={s['mean_r']}")


if __name__ == "__main__":
    main()
