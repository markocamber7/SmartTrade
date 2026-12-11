"""Round 29: Marko v4 (H4 IRL -> ERL bias, CISD + SMT on M15/M30/M5). Pre-registered in docs/EXPERIMENTS.md
("Krug 29") before the first run. One configuration, no parameter search.

python -m lab.marko_v4 [--dataset real|rw]     # writes lab/output/marko_v4[_rw].json
"""

from __future__ import annotations

import argparse
import json
import time
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import cost_for
from engine.data import Bars, load_m1, resample
from engine.simulator import simulate
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals
from lab import splits

CFG29 = StrategyConfig("marko_v4", {"tf": "M5", "exit": "htf_liq", "be": False})  # round 29: whole day
CFG30 = StrategyConfig("marko_v4", {"tf": "M5", "exit": "htf_liq", "be": False, "kz": "ldn_ny"})  # round 30: killzones
CFG = CFG29
PAIRS = [("EURUSD", "GBPUSD"), ("US500", "US100")]
GROUPS = {"FX (EURUSD + GBPUSD)": ("EURUSD", "GBPUSD"), "Indeksi (US500 + US100)": ("US500", "US100")}
YEARS = [2022, 2023, 2024, 2025]
TFS = ["M5", "M15", "H1", "H4", "D", "W"]
TRAIN_SHARE = 0.7
MIN_N = 30
RW_SEED = {"EURUSD": 2901, "GBPUSD": 2902, "US500": 2903, "US100": 2904}


def build_crypto(dataset: str) -> dict[str, Context]:
    """Round 31: BTCUSDT <-> ETHUSDT, Binance M5 log prices (whole history in data/raw/crypto)."""
    from engine.costs import CRYPTO_COST
    from lab.crypto import load_m5

    ctxs: dict[str, Context] = {}
    for sym, seed in (("BTCUSDT", 2905), ("ETHUSDT", 2906)):
        m5 = load_m5(sym, None)
        name = sym
        if dataset == "rw":
            from lab.randomwalk import random_walk_like

            m5, name = random_walk_like(m5, seed), f"{sym}_RW"
        bars = {}
        for tf in TFS:
            df = resample(m5, tf) if tf != "M5" else m5.assign(close_time=m5.index + pd.Timedelta(minutes=5))
            bars[tf] = Bars.from_frame(df, name, tf)
        ctxs[sym] = Context(bars, CRYPTO_COST)
    ctxs["BTCUSDT"].peer, ctxs["ETHUSDT"].peer = ctxs["ETHUSDT"], ctxs["BTCUSDT"]
    return ctxs


def build(dataset: str) -> dict[str, Context]:
    ctxs: dict[str, Context] = {}
    for a, b in PAIRS:
        for sym in (a, b):
            m1 = load_m1(sym, YEARS)
            name = sym
            if dataset == "rw":
                from lab.randomwalk import random_walk_like

                m1, name = random_walk_like(m1, RW_SEED[sym]), f"{sym}_RW"
            ctxs[sym] = Context({tf: Bars.from_frame(resample(m1, tf), name, tf) for tf in TFS}, cost_for(sym))
        ctxs[a].peer, ctxs[b].peer = ctxs[b], ctxs[a]
    return ctxs


def stats(rs: list[float]) -> dict[str, Any]:
    from engine.stats import summarize

    s = summarize(np.array(rs, float), with_ci=False)
    s.pop("ci", None)
    return s


def passes(s: dict) -> bool:
    p = s.get("p")
    return bool(s["n"] >= MIN_N and (s["mean_r"] or 0) > 0 and (1.0 if p is None else float(p)) < 0.05)


def run(dataset: str = "real", rnd: int = 29, variant: str = "kz") -> dict[str, Any]:
    from app.services.strategy_builder import oos_controls

    t_start = time.time()
    cfg = CFG29 if rnd == 29 or variant == "day" else CFG30
    ctxs = build(dataset)
    if rnd == 31:
        ctxs.update(build_crypto(dataset))
    per: dict[str, Any] = {}
    oos_by: dict[str, list[float]] = {}
    raws: dict[str, tuple] = {}
    for sym, ctx in ctxs.items():
        b = ctx.bars[CFG.entry_tf]
        trades, _ = simulate(b, generate_signals(ctx, cfg), ctx.cost)
        t0, t1 = int(b.t[0]), int(b.t[-1])
        cut = int(t0 + TRAIN_SHARE * (t1 - t0))
        is_r = [float(t.r) for t in trades if int(b.t[t.signal.i]) < cut]
        oos_r = [float(t.r) for t in trades if int(b.t[t.signal.i]) >= cut]
        oos_by[sym] = oos_r
        raws[sym] = (b, trades, ctx.cost, cut)
        by_tf: dict[str, list[float]] = {}
        for t in trades:
            by_tf.setdefault(t.signal.meta.get("cisd_tf", "?"), []).append(float(t.r))
        s_oos = stats(oos_r)
        per[sym] = {
            "cut": cut,
            "in_sample": stats(is_r),
            "is_r": is_r,
            "out_of_sample": s_oos,
            "oos_pass": passes(s_oos),
            "by_cisd_tf": {k: stats(v) for k, v in by_tf.items()},
            "exit_reasons": {r: sum(t.exit_reason == r for t in trades) for r in {t.exit_reason for t in trades}},
            "suspicious": bool(s_oos["n"] >= MIN_N and ((s_oos.get("pf") or 0) > 2 or (s_oos.get("win") or 0) > 0.7)),
            "controls": oos_controls({sym: raws[sym][:3]}, cut),
            "trades": [
                {
                    "time": int(b.t[t.signal.i]),
                    "direction": t.direction,
                    "tf": t.signal.meta.get("cisd_tf"),
                    "r": round(float(t.r), 3),
                    "exit": t.exit_reason,
                    "qt": t.signal.meta.get("qt"),
                }
                for t in trades
            ],
        }
    groups = {}
    gs: dict[str, tuple[str, ...]] = dict(GROUPS)
    if rnd == 31:
        gs["Kripto (BTC + ETH)"] = ("BTCUSDT", "ETHUSDT")
        gs["Sve (6 tržišta)"] = tuple(per)
    for g, syms in gs.items():
        s = stats([r for x in syms for r in oos_by[x]])
        si = stats([r for x in syms for r in per[x]["is_r"]])
        groups[g] = {"in_sample": si, "out_of_sample": s, "oos_pass": passes(s), "n_total": si["n"] + s["n"]}
    out = {
        "round": rnd,
        "dataset": dataset,
        "config": {"family": cfg.family, "params": cfg.params, "id": cfg.id},
        "per_market": per,
        "groups": groups,
        "seconds": round(time.time() - t_start, 1),
        "label": "NEPOTVRĐENO",
    }
    base = {29: "marko_v4", 30: "marko_v4_kz", 31: "marko_v4_r31" + ("_day" if variant == "day" else "")}[rnd]
    name = base + ("" if dataset == "real" else "_rw") + ".json"
    (splits.OUTPUT / name).write_text(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="real", choices=["real", "rw"])
    ap.add_argument("--round", type=int, default=29, choices=[29, 30, 31])
    ap.add_argument("--variant", default="kz", choices=["kz", "day"])  # round 31 second line: round-29 rules
    a = ap.parse_args()
    res = run(a.dataset, a.round, a.variant)
    for sym, r in res["per_market"].items():
        i, o = r["in_sample"], r["out_of_sample"]
        print(
            f"{sym}: IS n={i['n']} meanR={i['mean_r']} | OOS n={o['n']} meanR={o['mean_r']} p={o.get('p')} "
            f"win={o.get('win')} pf={o.get('pf')} pass={r['oos_pass']} "
            f"tf={ {k: v['n'] for k, v in r['by_cisd_tf'].items()} } "
            f"ctrl={r['controls'].get('beats_chance')}"
        )
    for g, r in res["groups"].items():
        print(g, r)
    print("s", res["seconds"])


if __name__ == "__main__":
    main()
