"""Round 68: ICT model zoo on M15/H1 with RR and stop-buffer optimization (1584 configs).

Pre-registered in docs/EXPERIMENTS.md. Reuses the round 66 signal and simulation logic.

PYTHONPATH=. python -m lab.ict68
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import ict66 as Z
from lab.ict64 import HD, YEARS
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict68"
FRAMES = {"m15": "15min", "h1": "1h"}
RRS = {"1.5r": 1.5, "2r": 2.0, "3r": 3.0}
TARGETS = (*RRS, "liq")
BUFFERS = {"b0": 0.0, "b25": 0.25}


def bars(m1: pd.DataFrame, freq: str) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(Z.NY)
    return (
        loc.resample(freq, label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        .dropna()
    )


def atr14(m: Z.Mkt) -> np.ndarray:
    pc = np.r_[np.nan, m.c[:-1]]
    tr = np.nanmax(np.vstack([m.h - m.l, np.abs(m.h - pc), np.abs(m.l - pc)]), axis=0)
    return pd.Series(tr).rolling(14).mean().to_numpy()  # value at i uses bars <= i (known at close of i)


def market_trades(inst: str, tf: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    m = Z.Mkt(bars(m1, FRAMES[tf]))
    atr = atr14(m)
    sigs = Z._signals(m)
    sh_hist, sl_hist = np.where(m.sh)[0] + 2, np.where(m.sl)[0] + 2
    sh_idx, sl_idx = np.where(m.sh)[0], np.where(m.sl)[0]
    rows: list[dict[str, Any]] = []
    for s in sigs:
        i, side = s["i"], s["side"]
        if np.isnan(atr[i]):
            continue
        known_sh = sh_idx[sh_hist <= i]
        known_sl = sl_idx[sl_hist <= i]
        for bname, bk in BUFFERS.items():
            stop = s["stop"] - side * bk * atr[i]
            risk = abs(s["px"] - stop)
            if risk <= 0:
                continue
            for tname in TARGETS:
                if tname in RRS:
                    tgt = s["px"] + side * RRS[tname] * risk
                else:
                    tgt = Z._liq_target(m, i, side, s["px"], risk, known_sh, known_sl)
                    if np.isnan(tgt):
                        continue
                res = Z._sim(m, s, tgt, side, stop, cost)
                if res is None:
                    continue
                r, g, f, fill = res
                rs = 1 if rng.random() < 0.5 else -1
                cr = Z._sim(m, s, fill + rs * abs(tgt - fill), rs, fill - rs * abs(fill - stop), cost, forced=(f, fill))
                rows.append(
                    {
                        "inst": inst,
                        "tf": tf,
                        "day": pd.Timestamp(m.days[m.day_id[i]]),
                        "t_sig": int(m.tm[i]),
                        "fill_i": f,
                        "side": side,
                        "entry": s["entry"],
                        "target": tname,
                        "buf": bname,
                        "bias_ok_sma": bool(m.bias[i] == side),
                        "bias_ok_mid": bool(not np.isnan(m.mo[i]) and (fill - m.mo[i]) * side < 0),
                        "r": r,
                        "gross_r": g,
                        "ctrl_r": cr[0] if cr else np.nan,
                    }
                )
    return pd.DataFrame(rows)


Cfg = tuple[str, str, str, str, str, str]


def configs() -> list[Cfg]:
    out: list[Cfg] = []
    for tf in FRAMES:
        for b in Z.BIASES:
            for t in TARGETS:
                for bu in BUFFERS:
                    out += [(tf, e, s, b, t, bu) for e in Z.ENTRIES for s in Z.SESSIONS]
                    out.append((tf, "sb", "sb", b, t, bu))
    return out


def select(df: pd.DataFrame, cfg: Cfg) -> pd.DataFrame:
    tf, e, s, b, t, bu = cfg
    x = df[(df.tf == tf) & (df.entry == e) & (df.target == t) & (df.buf == bu)]
    if s != "sb":
        lo, hi = Z.SESSIONS[s]
        x = x[(x.t_sig >= lo) & (x.t_sig < hi)]
    if b == "sma20":
        x = x[x.bias_ok_sma]
    elif b == "midnight":
        x = x[x.bias_ok_mid]
    return x.sort_values("fill_i").drop_duplicates(["inst", "day"], keep="first")


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(68)
    parts = []
    for k, v in HD.items():
        m1 = load_m1(v, YEARS)
        for tf in FRAMES:
            parts.append(market_trades(k, tf, m1, COSTS[k].round_trip, rng))
            print(k, tf, len(parts[-1]), flush=True)
    df = pd.concat(parts, ignore_index=True)
    df["year"] = df.day.dt.year
    groups = {cfg: select(df, cfg) for cfg in configs()}
    table: list[dict[str, Any]] = []
    for cfg, x in groups.items():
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
    cfgs = list(groups)
    for idx, t in enumerate(table):
        t["train_bh_pass"] = bool(ok[idx] and p[idx] < 1.0)
        if t["train_bh_pass"]:
            x = groups[cfgs[idx]]
            va = stats(x[x.year == 2024].r.to_numpy())
            t["validation_2024"] = va
            if va.get("n", 0) >= 50 and va["mean_r"] > 0 and va["p"] < 0.05:
                surv.append(t)
    k = len(surv)
    for t in surv:
        x = groups[tuple(t["cfg"].split("|"))]  # type: ignore[index]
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
    raw = {}
    for tf in FRAMES:
        for e in (*Z.ENTRIES, "sb"):
            x = df[(df.tf == tf) & (df.entry == e) & (df.target == "2r") & (df.buf == "b0")]
            raw[f"{tf}|{e}"] = {
                "n": len(x),
                "net": float(x.r.mean()) if len(x) else None,
                "gross": float(x.gross_r.mean()) if len(x) else None,
                "ctrl": float(x.ctrl_r.mean()) if len(x) else None,
            }
    res = {
        "round": 68,
        "n_configs": len(table),
        "n_configs_train_n100": len(n100),
        "n_configs_train_positive": int(sum(t["train"]["mean_r"] > 0 for t in n100)),
        "n_train_bh_pass": int(sum(t["train_bh_pass"] for t in table)),
        "n_val_survivors": k,
        "passes": [t["cfg"] for t in surv if t.get("passes")],
        "survivors": surv,
        "top10_train_info": ranked[:10],
        "raw_2r_b0_all_signals": raw,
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
