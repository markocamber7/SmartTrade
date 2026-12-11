"""Round 49: the "ORB scalper" from a TikTok video (pre-registered in docs/EXPERIMENTS.md).

PYTHONPATH=. python -m lab.orb49
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "orb49"
NY = "America/New_York"
GRID = list(itertools.product(("opposite", "mid"), (0.5, 1.0, 1.5, 2.0), (False, True)))


def day_trades(m1: pd.DataFrame, cost: float) -> pd.DataFrame:
    """One row per day per config: signal on the first M15 close beyond the 9:30–9:45 range, exit SL/TP/12:00."""
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    rows = []
    ranges: list[float] = []
    for day, d in loc.groupby(loc.index.date):
        sess = d.between_time("09:30", "11:59")
        if len(sess) < 100:
            continue
        rng = sess.between_time("09:30", "09:44")
        if len(rng) < 10:
            continue
        hi, lo = rng["high"].max(), rng["low"].min()
        width = hi - lo
        med = np.median(ranges[-20:]) if len(ranges) >= 20 else np.nan
        ranges.append(width)
        m15 = (
            sess.between_time("09:45", "11:59")
            .resample("15min", label="left", closed="left")
            .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
            .dropna()
        )
        sig = None
        for t, b in m15.iterrows():
            if t.hour == 11 and t.minute == 45:
                break
            if b.close > hi:
                sig = (t + pd.Timedelta(minutes=15), 1, b.close)
                break
            if b.close < lo:
                sig = (t + pd.Timedelta(minutes=15), -1, b.close)
                break
        if sig is None or width <= 0:
            continue
        t0, s, entry = sig
        after = sess[sess.index >= t0]
        for stop_mode, tp_r, filt in GRID:
            if filt and not (np.isfinite(med) and width >= med):
                continue
            stop = (lo if s > 0 else hi) if stop_mode == "opposite" else (hi + lo) / 2
            risk = (entry - stop) * s
            if risk <= 0:
                continue
            tp = entry + s * tp_r * risk
            px, why = (after["close"].iloc[-1] if len(after) else entry), "12:00"
            for _, b in after.iterrows():
                if (b.low <= stop) if s > 0 else (b.high >= stop):
                    px, why = stop, "SL"
                    break
                if (b.high >= tp) if s > 0 else (b.low <= tp):
                    px, why = tp, "TP"
                    break
            rows.append(
                {
                    "day": pd.Timestamp(day),
                    "cfg": f"{stop_mode}|{tp_r}|{'atr' if filt else 'none'}",
                    "side": s,
                    "r": ((px - entry) * s - cost) / risk,
                    "gross_r": (px - entry) * s / risk,
                    "why": why,
                    "risk_pts": risk,
                }
            )
    return pd.DataFrame(rows)


def stats(r: np.ndarray, tp_small: bool = False) -> dict[str, Any]:
    if len(r) == 0:
        return {"n": 0}
    top = np.sort(r)[:-5] if len(r) > 5 else r[:0]
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    pf = float(pos / neg) if neg > 0 else None
    return {
        "n": int(len(r)),
        "mean_r": float(r.mean()),
        "p": float(p_value_positive_mean(r)),
        "win": float((r > 0).mean()),
        "pf": pf,
        "total_r": float(r.sum()),
        "without_top5": float(top.mean()) if len(top) else None,
    }


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    res: dict[str, Any] = {"round": 49}
    nq = day_trades(load_m1("NSXUSD", [2022, 2023, 2024, 2025]), COSTS["US100"].round_trip)
    nq["year"] = nq["day"].dt.year
    train = nq[nq.year <= 2023]
    table: dict[str, dict[str, Any]] = {
        c: {"train": stats(g.r.to_numpy()), "gross_train_mean": float(g.gross_r.mean())}
        for c, g in train.groupby("cfg")
    }
    best = max(table, key=lambda c: table[c]["train"]["mean_r"])
    pick = nq[nq.cfg == best]
    val, test = pick[pick.year == 2024], pick[pick.year == 2025]
    tv, tt = stats(val.r.to_numpy()), stats(test.r.to_numpy())
    tp_small = best.split("|")[1] == "0.5"
    ok = (
        tv.get("mean_r", -1) > 0
        and tt.get("n", 0) >= 100
        and tt["mean_r"] > 0
        and tt["p"] < 0.05
        and (tt["without_top5"] or -1) > 0
    )
    sus = (tt.get("pf") or 0) > 2 or (not tp_small and tt.get("win", 0) > 0.7)
    sp = day_trades(load_m1("SPXUSD", [2025]), COSTS["US500"].round_trip)
    res.update(
        {
            "grid_train": table,
            "picked": best,
            "validation_2024": tv,
            "test_2025": tt,
            "test_gross_mean_r": float(test.gross_r.mean()) if len(test) else None,
            "median_risk_pts": float(pick.risk_pts.median()),
            "cost_pts": COSTS["US100"].round_trip,
            "all_configs_2025": {c: stats(g.r.to_numpy()) for c, g in nq[nq.year == 2025].groupby("cfg")},
            "us500_2025_same_cfg": stats(sp[sp.cfg == best].r.to_numpy()),
            "passes": bool(ok and not sus),
            "suspicious": bool(ok and sus),
            "video_claim": {"trades": 2270, "win": 0.799, "pf": 1.258, "alt": "2177 tradeova, win 51 %, +271 %"},
            "no_data": "RVOL filtar: HistData nema volumen; točni parametri filtara iz videa nisu prikazani.",
        }
    )
    for c, v in sorted(table.items(), key=lambda kv: -kv[1]["train"]["mean_r"]):
        print(
            c,
            round(v["train"]["mean_r"], 3),
            v["train"]["n"],
            "win",
            round(v["train"]["win"], 2),
            "gross",
            round(v["gross_train_mean"], 3),
        )
    print("PICK", best, "VAL", tv, "TEST", tt, "US500", res["us500_2025_same_cfg"], "pass", res["passes"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, default=str, indent=1))
    return res


if __name__ == "__main__":
    run()
