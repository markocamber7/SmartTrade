"""Krug 135: sve dosadašnje FX/zlato strategije na svježim Binance podacima (2021, 2026).

PYTHONPATH=. python -m lab.fresh135 [A|B|C]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import cost_for
from engine.data import Bars, drop_weekend, resample
from engine.stats import benjamini_hochberg, p_value_positive_mean
from engine.strategies.context import Context
from lab.orb49 import stats

D = Path(__file__).parent / "output" / "fresh135"
TFS = ["M5", "M15", "H1", "H4", "D", "W"]
MARKETS = {  # (market, year) -> binance file stem
    ("EURUSD", 2021): "EURUSDT_2021",
    ("EURUSD", 2026): "EURUSDT_2026",
    ("GBPUSD", 2026): "GBPUSDT_2026",
    ("XAUUSD", 2021): "PAXGUSDT_2021",
    ("XAUUSD", 2026): "PAXGUSDT_2026",
}
Q = 0.10


def m1(stem: str) -> pd.DataFrame:
    df = pd.read_pickle(D / f"{stem}.pkl")[["open", "high", "low", "close"]]
    return drop_weekend(df)


def contexts() -> dict[tuple[str, int], Context]:
    ctxs = {}
    for (sym, yr), stem in MARKETS.items():
        if not (D / f"{stem}.pkl").exists():
            continue
        x = m1(stem)
        ctxs[(sym, yr)] = Context({tf: Bars.from_frame(resample(x, tf), sym, tf) for tf in TFS}, cost_for(sym))
    if ("EURUSD", 2026) in ctxs and ("GBPUSD", 2026) in ctxs:
        ctxs[("EURUSD", 2026)].peer, ctxs[("GBPUSD", 2026)].peer = ctxs[("GBPUSD", 2026)], ctxs[("EURUSD", 2026)]
    return ctxs


def judge(rows: pd.DataFrame, key: str, with_ctrl: bool) -> list[dict[str, Any]]:
    out = []
    for cfg, g in rows.groupby(key):
        r = g["r"].to_numpy()
        s = stats(r)
        s["cfg"] = cfg
        s["years"] = {int(y): float(v) for y, v in g.groupby("year")["r"].mean().items()}
        s["markets"] = {m: float(v) for m, v in g.groupby("inst")["r"].mean().items()}
        if with_ctrl:
            s["ctrl"] = float(np.nanmean(g["ctrl_r"]))
        out.append(s)
    p = np.array([s["p"] if s["n"] >= 50 and s["mean_r"] > 0 else 1.0 for s in out])
    ok = benjamini_hochberg(p, Q)[0] if len(p) else np.array([], bool)
    for s, flag, pv in zip(out, ok, p, strict=True):
        checks = {
            "n>=50": s["n"] >= 50,
            "mean>0": s["mean_r"] > 0,
            "bh_fdr": bool(flag) and pv < 1.0,
            "both_years>0": len(s["years"]) == 2 and min(s["years"].values()) > 0,
            "no_top5>0": (s["without_top5"] or -1) > 0,
        }
        if with_ctrl:
            checks["above_ctrl"] = s["mean_r"] > s["ctrl"]
        s["checks"] = checks
        s["pass"] = all(checks.values())
        s["suspicious"] = bool(s["n"] >= 50 and ((s["pf"] or 0) > 2 or s["win"] > 0.7))
    return out


def block_a() -> pd.DataFrame:
    from engine.simulator import simulate
    from engine.strategies.registry import generate_signals
    from lab.experiments import ROUNDS, all_configs_through

    cfgs = all_configs_through(max(ROUNDS))
    ctxs = contexts()
    rows = []
    for k, cfg in enumerate(cfgs):
        for (sym, yr), ctx in ctxs.items():
            try:
                sigs = generate_signals(ctx, cfg)
                trades, _ = simulate(ctx.bars[cfg.entry_tf], sigs, ctx.cost)
            except (AssertionError, KeyError, IndexError, ValueError):
                continue
            rows += [{"cfg": cfg.id, "family": cfg.family, "inst": sym, "year": yr, "r": float(t.r)} for t in trades]
        if k % 50 == 0:
            print(f"A {k}/{len(cfgs)}", flush=True)
    return pd.DataFrame(rows)


def block_bc(which: str) -> pd.DataFrame:
    from engine.costs import COSTS

    rng = np.random.default_rng(135)
    parts = []
    for (sym, yr), stem in MARKETS.items():
        if not (D / f"{stem}.pkl").exists():
            continue
        x = m1(stem)
        if which == "B":
            from lab import ict66 as Z

            df = Z.market_trades(sym, x, COSTS[sym].round_trip, rng)
            sel = Z.configs()
            pick = Z.select
        else:
            from lab import ict70 as Z
            from lab.ict68 import bars

            htfs = {hn: Z.Htf(bars(x, f), f) for hn, f in Z.HTF.items()}
            df = pd.concat(
                [Z.market_trades(sym, lt, x, htfs, COSTS[sym].round_trip, rng) for lt in Z.LTF], ignore_index=True
            )
            sel = Z.configs()
            pick = Z.select
        df["inst"] = sym
        df["year"] = yr
        df["inst_y"] = f"{sym}_{yr}"
        rows = []
        for cfg in sel:
            y = pick(df.assign(inst=df["inst_y"]), cfg)
            if len(y):
                rows.append(y.assign(cfg="|".join(cfg), inst=sym, year=yr)[["cfg", "inst", "year", "r", "ctrl_r"]])
        parts += rows
        print(which, sym, yr, len(df), flush=True)
    return pd.concat(parts, ignore_index=True)


def main(block: str) -> None:
    rows = block_a() if block == "A" else block_bc(block)
    res = judge(rows, "cfg", with_ctrl=block != "A")
    res.sort(key=lambda s: s.get("p", 1.0))
    passed = [s for s in res if s["pass"]]
    rep = {
        "block": block,
        "configs": len(res),
        "n_trades": int(len(rows)),
        "passed": passed,
        "n_mean_pos_n50": int(sum(1 for s in res if s["n"] >= 50 and s["mean_r"] > 0)),
        "n_n50": int(sum(1 for s in res if s["n"] >= 50)),
        "top10": res[:10],
        "overall_mean_r": float(rows["r"].mean()) if len(rows) else None,
    }
    (D / f"report_{block}.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({k: v for k, v in rep.items() if k != "top10"}, indent=1, default=str)[:3000])
    for s in rep["top10"]:
        print(s["cfg"], s["n"], round(s["mean_r"], 3), round(s["p"], 4), s["years"], s["pass"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "A")
