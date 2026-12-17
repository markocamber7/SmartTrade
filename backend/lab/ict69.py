"""Round 69: higher-timeframe ICT bias x all ICT entries (3564 configs), pre-registered in docs/EXPERIMENTS.md.

PYTHONPATH=. python -m lab.ict69
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import ict66 as Z
from lab.ict64 import HD, YEARS
from lab.ict68 import bars
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict69"
FRAMES = {"m5": "5min", "m15": "15min", "h1": "1h"}
TARGETS = ("2r", "3r", "liq")
RR = {"2r": 2.0, "3r": 3.0}
BIAS = ("none", "sma20", "pdclose", "weekly", "ipda", "all3")
MID = ("any", "mid")


def day_biases(m: Z.Mkt) -> dict[str, np.ndarray]:
    """Per-day bias in {-1, 0, 1}, each using data up to the previous day's close only."""
    g = pd.Series(m.h).groupby(m.day_id)
    dh, dl = g.max().to_numpy(), pd.Series(m.l).groupby(m.day_id).min().to_numpy()
    dc = pd.Series(m.c).groupby(m.day_id).last().to_numpy()
    nd = len(dc)
    # pdclose: yesterday's close beyond the day-before's range
    pdc = np.zeros(nd)
    pdc[2:] = np.where(dc[1:-1] > dh[:-2], 1, np.where(dc[1:-1] < dl[:-2], -1, 0))
    # weekly: last completed week's close vs SMA10 of weekly closes
    wk = pd.PeriodIndex(pd.DatetimeIndex(m.days), freq="W-SUN")
    wser = pd.Series(dc, index=wk).groupby(level=0).last()
    wsma = wser.rolling(10).mean()
    wb = np.sign(wser - wsma).fillna(0).shift(1).fillna(0)
    wkb = wb.reindex(wk).to_numpy()
    # ipda: yesterday's close vs equilibrium of the last 20 days' range (discount -> long)
    h20 = pd.Series(dh).rolling(20).max().to_numpy()
    l20 = pd.Series(dl).rolling(20).min().to_numpy()
    eq = (h20 + l20) / 2
    ip = np.where(np.isnan(eq), 0, np.where(dc < eq, 1, np.where(dc > eq, -1, 0)))
    ipb = np.r_[0, ip[:-1]]
    sma = pd.Series(dc).rolling(20).mean().to_numpy()
    sb = np.where(np.isnan(sma), 0, np.sign(dc - sma))
    smab = np.r_[0, sb[:-1]]
    all3 = np.where((smab == wkb) & (wkb == ipb), smab, 0)
    return {"sma20": smab, "pdclose": pdc, "weekly": wkb, "ipda": ipb, "all3": all3, "_dc": dc}


def market_trades(inst: str, tf: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    m = Z.Mkt(bars(m1, FRAMES[tf]))
    db = day_biases(m)
    sigs = Z._signals(m)
    sh_hist, sl_hist = np.where(m.sh)[0] + 2, np.where(m.sl)[0] + 2
    sh_idx, sl_idx = np.where(m.sh)[0], np.where(m.sl)[0]
    rows: list[dict[str, Any]] = []
    for s in sigs:
        i, side = s["i"], s["side"]
        risk = abs(s["px"] - s["stop"])
        if risk <= 0:
            continue
        d = m.day_id[i]
        known_sh = sh_idx[sh_hist <= i]
        known_sl = sl_idx[sl_hist <= i]
        for tname in TARGETS:
            if tname in RR:
                tgt = s["px"] + side * RR[tname] * risk
            else:
                tgt = Z._liq_target(m, i, side, s["px"], risk, known_sh, known_sl)
                if np.isnan(tgt):
                    continue
            res = Z._sim(m, s, tgt, side, s["stop"], cost)
            if res is None:
                continue
            r, g, f, fill = res
            rs = 1 if rng.random() < 0.5 else -1
            cr = Z._sim(
                m, s, fill + rs * abs(tgt - fill), rs, fill - rs * abs(fill - s["stop"]), cost, forced=(f, fill)
            )
            row = {
                "inst": inst,
                "tf": tf,
                "day": pd.Timestamp(m.days[d]),
                "t_sig": int(m.tm[i]),
                "fill_i": f,
                "side": side,
                "entry": s["entry"],
                "target": tname,
                "mid_ok": bool(not np.isnan(m.mo[i]) and (fill - m.mo[i]) * side < 0),
                "r": r,
                "gross_r": g,
                "ctrl_r": cr[0] if cr else np.nan,
            }
            for b in BIAS[1:]:
                row["b_" + b] = bool(db[b][d] == side)
            rows.append(row)
    out = pd.DataFrame(rows)
    # informational: how often each bias calls the day's direction (close vs open of the day)
    do = pd.Series(m.o).groupby(m.day_id).first().to_numpy()
    up = np.sign(db["_dc"] - do)
    hit = {}
    for b in BIAS[1:]:
        k = db[b] != 0
        hit[b] = (int(k.sum()), float((db[b][k] == up[k]).mean()) if k.any() else None)
    out.attrs["hit"] = hit
    return out


Cfg = tuple[str, str, str, str, str, str]


def configs() -> list[Cfg]:
    out: list[Cfg] = []
    for tf in FRAMES:
        for b in BIAS:
            for mi in MID:
                for t in TARGETS:
                    out += [(tf, e, s, b, mi, t) for e in Z.ENTRIES for s in Z.SESSIONS]
                    out.append((tf, "sb", "sb", b, mi, t))
    return out


def select(df: pd.DataFrame, cfg: Cfg) -> pd.DataFrame:
    tf, e, s, b, mi, t = cfg
    x = df[(df.tf == tf) & (df.entry == e) & (df.target == t)]
    if s != "sb":
        lo, hi = Z.SESSIONS[s]
        x = x[(x.t_sig >= lo) & (x.t_sig < hi)]
    if b != "none":
        x = x[x["b_" + b]]
    if mi == "mid":
        x = x[x.mid_ok]
    return x.sort_values("fill_i").drop_duplicates(["inst", "day"], keep="first")


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(69)
    parts = []
    hits: dict[str, Any] = {}
    for k, v in HD.items():
        m1 = load_m1(v, YEARS)
        for tf in FRAMES:
            p = market_trades(k, tf, m1, COSTS[k].round_trip, rng)
            if tf == "h1":
                hits[k] = p.attrs["hit"]
            parts.append(p)
            print(k, tf, len(p), flush=True)
        del m1
    df = pd.concat(parts, ignore_index=True)
    del parts
    df["year"] = df.day.dt.year
    cfgs = configs()
    table: list[dict[str, Any]] = []
    for cfg in cfgs:
        x = select(df, cfg)
        tr = x[x.year <= 2023]
        table.append(
            {
                "cfg": "|".join(cfg),
                "train": stats(tr.r.to_numpy()),
                "train_gross": float(tr.gross_r.mean()) if len(tr) else None,
                "train_ctrl": float(tr.ctrl_r.mean()) if len(tr) else None,
            }
        )
    p = np.array(
        [t["train"].get("p", 1.0) if t["train"].get("n", 0) >= 100 and t["train"]["mean_r"] > 0 else 1.0 for t in table]
    )
    ok = Z.bh(p, 0.10)
    surv: list[dict[str, Any]] = []
    for idx, t in enumerate(table):
        t["train_bh_pass"] = bool(ok[idx] and p[idx] < 1.0)
        if t["train_bh_pass"]:
            x = select(df, cfgs[idx])
            va = stats(x[x.year == 2024].r.to_numpy())
            t["validation_2024"] = va
            if va.get("n", 0) >= 50 and va["mean_r"] > 0 and va["p"] < 0.05:
                t["_i"] = idx
                surv.append(t)
    k = len(surv)
    for t in surv:
        x = select(df, cfgs[t.pop("_i")])
        y = x[x.year == 2025]
        te = stats(y.r.to_numpy())
        t["test_2025"] = te
        t["test_ctrl"] = float(y.ctrl_r.mean()) if len(y) else None
        suspect = bool(te.get("n") and ((te["pf"] or 0) > 2 or te["win"] > 0.7))
        t["passes"] = bool(
            te.get("n", 0) >= 50
            and te["mean_r"] > 0
            and te["p"] < 0.05 / k
            and (te["without_top5"] or -1) > 0
            and te["mean_r"] > (t["test_ctrl"] or 0)
            and not suspect
        )
    n100 = [t for t in table if t["train"].get("n", 0) >= 100]
    ranked = sorted(n100, key=lambda t: t["train"]["mean_r"], reverse=True)
    # per bias: best train mean among configs, and pooled gross over all signals (2R) agreeing with the bias
    by_bias = {}
    for b in BIAS:
        x = df[df.target == "2r"]
        if b != "none":
            x = x[x["b_" + b]]
        tr = x[x.year <= 2023]
        by_bias[b] = {
            "n_signals_train": len(tr),
            "train_net": float(tr.r.mean()),
            "train_gross": float(tr.gross_r.mean()),
            "n_cfg_train_positive": int(sum(t["train"]["mean_r"] > 0 for t in n100 if t["cfg"].split("|")[3] == b)),
            "n_cfg_n100": int(sum(t["cfg"].split("|")[3] == b for t in n100)),
        }
    res = {
        "round": 69,
        "n_configs": len(table),
        "n_configs_train_n100": len(n100),
        "n_configs_train_positive": int(sum(t["train"]["mean_r"] > 0 for t in n100)),
        "n_train_bh_pass": int(sum(t["train_bh_pass"] for t in table)),
        "n_val_survivors": k,
        "passes": [t["cfg"] for t in surv if t.get("passes")],
        "survivors": surv,
        "by_bias": by_bias,
        "bias_day_direction_hit_h1": hits,
        "top10_train_info": ranked[:10],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    (OUT / "table.json").write_text(json.dumps(table, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k not in ("survivors", "top10_train_info")}, indent=1, default=str))
    for t in r["top10_train_info"]:
        print(t["cfg"], json.dumps(t["train"]), t.get("validation_2024", {}).get("mean_r"))
