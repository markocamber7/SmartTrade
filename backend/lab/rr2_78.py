"""Round 78: every strategy tested so far, re-run with a fixed 1:2 risk-reward target.

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.rr2_78 [engine|lab|all]
"""

from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.ict66 import bh
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "rr2_78"
HD = {"EURUSD": "EURUSD", "GBPUSD": "GBPUSD", "XAUUSD": "XAUUSD", "US500": "SPXUSD", "US100": "NSXUSD"}
YEARS = [2022, 2023, 2024, 2025]
TFS = ["M5", "M15", "H1", "H4", "D", "W"]
DROP = {"be", "partial", "tp", "min_rr", "exit"}


# ------------------------------------------------------------------ A. engine configurations
def engine_configs():
    from engine.strategies.registry import StrategyConfig
    from lab.experiments import all_configs_through
    from lab.marko_v4 import CFG29, CFG30

    out, seen = [], set()
    for c in [*all_configs_through(99), CFG29, CFG30]:
        p = {k: v for k, v in c.params.items() if k not in DROP}
        p.update(exit="rr2", be=False)
        n = StrategyConfig(c.family, p)
        if n.id not in seen:
            seen.add(n.id)
            out.append(n)
    return out


_CTX: dict = {}


def _group(cfgs):
    from engine.simulator import simulate
    from engine.strategies.registry import generate_signals

    out = []
    for cfg in cfgs:
        per: dict[str, list[float]] = defaultdict(list)
        for ctx in _CTX.values():
            try:
                sigs = generate_signals(ctx, cfg)
                trades, _ = simulate(ctx.bars[cfg.entry_tf], sigs, ctx.cost)
            except Exception as e:  # a family that needs data these markets lack (e.g. order flow)
                per["error"].append(str(e)[:80])
                continue
            bt = ctx.bars[cfg.entry_tf].t
            for t in trades:
                y = pd.Timestamp(int(bt[t.signal.i]), unit="s").year
                per[str(y)].append(float(t.r))
        out.append((cfg.id, cfg.family, dict(per)))
    return out


def run_engine() -> dict[str, Any]:
    from engine.costs import cost_for
    from engine.data import Bars, load_m1, resample
    from engine.strategies.context import Context
    from engine.strategies.registry import _detect_key

    global _CTX
    cfgs = engine_configs()
    ctxs = {}
    for sym, hd in HD.items():
        m1 = load_m1(hd, YEARS)
        ctxs[sym] = Context({tf: Bars.from_frame(resample(m1, tf), sym, tf) for tf in TFS}, cost_for(sym))
    ctxs["EURUSD"].peer, ctxs["GBPUSD"].peer = ctxs["GBPUSD"], ctxs["EURUSD"]
    ctxs["US500"].peer, ctxs["US100"].peer = ctxs["US100"], ctxs["US500"]
    _CTX = ctxs
    groups = defaultdict(list)
    for c in cfgs:
        groups[_detect_key(c)].append(c)
    tasks = sorted(groups.values(), key=len, reverse=True)
    res = {}
    t0 = time.time()
    with mp.get_context("fork").Pool(4) as pool:
        for k, chunk in enumerate(pool.imap_unordered(_group, tasks)):
            for cid, fam, per in chunk:
                res[cid] = (fam, per)
            if k % 10 == 0:
                print(f"  engine {len(res)}/{len(cfgs)} {time.time() - t0:.0f}s", flush=True)
    table = []
    for cid, (fam, per) in res.items():

        def yr(ys, per=per):
            return np.array([r for y in ys for r in per.get(str(y), [])])

        tr, va, te, al = yr([2022, 2023]), yr([2024]), yr([2025]), yr(YEARS)
        table.append(
            {
                "id": cid,
                "family": fam,
                "train": stats(tr),
                "val": stats(va),
                "test": stats(te),
                "all": stats(al),
                "errors": len(per.get("error", [])),
            }
        )
    p = np.array(
        [t["train"].get("p", 1.0) if t["train"].get("n", 0) >= 100 and t["train"]["mean_r"] > 0 else 1.0 for t in table]
    )
    ok = bh(p, 0.10)
    surv = []
    for t, f, pi in zip(table, ok, p, strict=True):
        t["train_bh"] = bool(f and pi < 1)
        if t["train_bh"] and t["val"].get("mean_r", -1) > 0 and t["val"]["p"] < 0.05:
            surv.append(t)
    k = max(len(surv), 1)
    for t in surv:
        te = t["test"]
        t["passes"] = bool(
            te.get("n", 0) >= 50
            and te["mean_r"] > 0
            and te["p"] < 0.05 / k
            and (te["without_top5"] or -1) > 0
            and (te["pf"] or 0) <= 2
            and te["win"] <= 0.7
        )
    fam = {}
    for t in table:
        f = fam.setdefault(t["family"], {"configs": 0, "n100": 0, "pos_all": 0, "best_all": None})
        f["configs"] += 1
        a = t["all"]
        if a.get("n", 0) >= 100:
            f["n100"] += 1
            f["pos_all"] += int(a["mean_r"] > 0)
            if f["best_all"] is None or a["mean_r"] > f["best_all"][1]:
                f["best_all"] = (t["id"], a["mean_r"], a["n"], a["p"])
    n100 = [t for t in table if t["all"].get("n", 0) >= 100]
    return {
        "n_configs": len(table),
        "n_all_n100": len(n100),
        "n_all_positive": int(sum(t["all"]["mean_r"] > 0 for t in n100)),
        "n_train_bh": int(sum(t["train_bh"] for t in table)),
        "n_val_survivors": len(surv),
        "passes": [t["id"] for t in surv if t.get("passes")],
        "survivors": surv,
        "by_family": fam,
        "top15_all": sorted(n100, key=lambda t: t["all"]["mean_r"], reverse=True)[:15],
        "table": table,
    }


# ------------------------------------------------------------------ B. lab models with a forced 2R target
def _two_r(entry: float, stop: float) -> float:
    return entry + 2 * (entry - stop)


def run_lab() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1
    from lab import ict64, ict65, ict66, ict67, ict68, ict71

    o64 = ict64._trade
    ict64._trade = lambda side, entry, stop, target, h, lo, c, cost: o64(
        side, entry, stop, _two_r(entry, stop), h, lo, c, cost
    )
    ict65._trade = ict64._trade
    o67 = ict67.sim
    ict67.sim = lambda o, h, lo, c, f, fill, side, stop, target, ex, limit, cost: o67(
        o, h, lo, c, f, fill, side, stop, _two_r(fill, stop), ex, limit, cost
    )
    o71 = ict71._sim
    ict71._sim = lambda h, lo, c, p, end, fill, side, ds, dt, cost: o71(h, lo, c, p, end, fill, side, ds, 2 * ds, cost)
    ict66.TARGETS = ("2r",)
    ict68.TARGETS = ("2r",)
    ict68.RRS = {"2r": 2.0}
    ict68.BUFFERS = {"b0": 0.0}

    rng = np.random.default_rng(78)

    def _day(v):  # mixed tz-aware/naive -> naive UTC
        return pd.to_datetime(pd.Series(v), utc=True).dt.tz_localize(None).to_numpy()

    rows: list[pd.DataFrame] = []

    def add(df: pd.DataFrame, model: str, col: str = "model") -> None:
        if len(df):
            x = pd.DataFrame(
                {
                    "model": model if col is None else df[col].map(lambda v: f"{model}|{v}"),
                    "day": _day(df["day"]),
                    "r": df["r"].to_numpy(),
                }
            )
            rows.append(x)

    m1s = {k: load_m1(v, YEARS) for k, v in HD.items()}
    print("lab: loaded", flush=True)
    # 64 Silver Bullet M1, CBDR
    sb = pd.DataFrame([r for k, m in m1s.items() for r in ict64.silver_bullet(k, m, COSTS[k].round_trip, rng)])
    add(sb[~sb.control], "64_silver_bullet_M1", None)
    cb = pd.DataFrame([r for k in ("EURUSD", "GBPUSD") for r in ict64.cbdr(k, m1s[k], COSTS[k].round_trip, rng)])
    add(cb[~cb.control], "64_cbdr", None)
    # 65 ORG / midnight open
    r65: list[dict[str, Any]] = []
    for k in ("US100", "US500"):
        r65 += ict65.org_models(k, m1s[k], COSTS[k].round_trip, rng)[0]
    for k, m in m1s.items():
        r65 += ict65.midnight_open(k, m, COSTS[k].round_trip, rng)
    d65 = pd.DataFrame(r65)
    add(d65[~d65.control], "65")
    print("lab: 64/65 done", flush=True)
    # 67 intraday + crypto daily
    i67 = pd.DataFrame([r for k, m in m1s.items() for r in ict67.intraday_models(k, m, COSTS[k].round_trip, rng)])
    add(i67, "67")
    import glob

    from lab import survivor51 as S

    data = {Path(f).stem: pd.read_pickle(f) for f in sorted(glob.glob(str(S.OUT / "d" / "*.pkl")))}
    data = {k: v for k, v in data.items() if len(v)}
    uni = S.universe(data)
    d67 = []
    for sym, d in data.items():
        mem = uni.get(sym)
        d67 += ict67.daily_models(sym, d, mem, ict67.CRYPTO_COST, rng)
    d67 = pd.DataFrame(d67)
    add(d67, "67crypto")
    print("lab: 67 done", flush=True)
    # 71 D-phase chains (loose)
    t71 = pd.concat([ict71.market_trades(k, m, COSTS[k].round_trip, rng) for k, m in m1s.items()])
    add(t71[t71.variant.str.endswith("_L")], "71", "variant")
    # 55 D-phase V2 equivalent with r_2R
    from lab import dphase55 as D55

    ev = pd.concat([D55.events(s) for s in ("XAUUSD", "EURUSD", "GBPUSD", "US500", "US100")])
    for cfg in [("none", "sweep_close", "Q23", "2R"), ("week", "sweep_close", "Q23", "2R")]:
        s = D55.select(ev, cfg)
        rows.append(pd.DataFrame({"model": f"55_dphase|{'|'.join(cfg)}", "day": _day(s.index), "r": s.to_numpy()}))
    print("lab: dphase done", flush=True)
    # 66 (M5) and 68 (M15, H1) ICT zoo by entry
    for k, m in m1s.items():
        z = ict66.market_trades(k, m, COSTS[k].round_trip, rng)
        z = z.sort_values("fill_i").drop_duplicates(["inst", "day", "entry"], keep="first")
        add(z, "66_M5", "entry")
        for tf in ("m15", "h1"):
            z = ict68.market_trades(k, tf, m, COSTS[k].round_trip, rng)
            z = z.sort_values("fill_i").drop_duplicates(["inst", "day", "entry"], keep="first")
            add(z, f"68_{tf.upper()}", "entry")
        print("lab: zoo", k, flush=True)
    # 77 ORB with 2R
    from lab import orb77

    for k in ("US100", "US500"):
        o = orb77.trades(m1s[k], COSTS[k].round_trip, k)
        o = o[(o.tgt == 2.0) & (o.stop == "opp")]
        o = o.assign(cfg=o.orb.astype(str) + "min_" + o.entry)
        add(o, f"77_orb_{k}", "cfg")
    df = pd.concat(rows, ignore_index=True)
    models = sorted(df.model.unique())
    K = len(models)
    out = {}
    for mname in models:
        x = df[df.model == mname].sort_values("day")
        r = x.r.to_numpy()
        st = stats(r)
        half = len(r) // 2
        h1, h2 = (float(r[:half].mean()), float(r[half:].mean())) if len(r) > 1 else (None, None)
        st["h1"], st["h2"] = h1, h2
        st["passes"] = bool(
            st.get("n", 0) >= 100
            and st["mean_r"] > 0
            and st["p"] < 0.05 / K
            and h1 > 0
            and h2 > 0
            and (st["without_top5"] or -1) > 0
            and (st["pf"] or 0) <= 2
            and st["win"] <= 0.7
        )
        st["by_year"] = {int(y): round(float(g.r.mean()), 3) for y, g in x.groupby(x.day.dt.year)}
        out[mname] = st
    return {"K": K, "models": out, "passes": [m for m, s in out.items() if s["passes"]]}


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    OUT.mkdir(parents=True, exist_ok=True)
    if what in ("lab", "all"):
        lab = run_lab()
        (OUT / "lab.json").write_text(json.dumps(lab, indent=1, default=str))
        print("LAB passes", lab["passes"])
    if what in ("engine", "all"):
        eng = run_engine()
        (OUT / "engine_table.json").write_text(json.dumps(eng.pop("table"), indent=0, default=str))
        (OUT / "engine.json").write_text(json.dumps(eng, indent=1, default=str))
        print(
            "ENGINE",
            {
                k: eng[k]
                for k in ("n_configs", "n_all_n100", "n_all_positive", "n_train_bh", "n_val_survivors", "passes")
            },
        )
