"""Round 61: first NY-open M5 candle vs EMA 12 (TikTok / QuantLab video), pre-registered in docs/EXPERIMENTS.md.

PYTHONPATH=. python -m lab.nyema61
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "nyema61"
NY = "America/New_York"
MODES = ("T1_ema_close", "T2_atr2_chandelier", "T3_prev_candle")


def _m5(m1: pd.DataFrame) -> pd.DataFrame:
    m5 = (
        m1.resample("5min", label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        .dropna()
    )
    m5["ema"] = m5["close"].ewm(span=12, adjust=False).mean()
    pc = m5["close"].shift(1)
    tr = pd.concat([m5.high - m5.low, (m5.high - pc).abs(), (m5.low - pc).abs()], axis=1).max(axis=1)
    m5["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    return m5


def day_trades(m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    m5 = _m5(loc)
    rows = []
    for day, d in loc.groupby(loc.index.date):
        sess = d.between_time("09:30", "15:54")
        if len(sess) < 300:
            continue
        first_t = pd.Timestamp(day).tz_localize(NY) + pd.Timedelta(hours=9, minutes=30)
        if first_t not in m5.index:
            continue
        fb = m5.loc[first_t]
        side_sig = 1 if fb.close > fb.ema else -1 if fb.close < fb.ema else 0
        if side_sig == 0:
            continue
        after = sess[sess.index >= first_t + pd.Timedelta(minutes=5)]
        if after.empty:
            continue
        lo_t, hi_t = first_t + pd.Timedelta(minutes=5), first_t + pd.Timedelta(hours=6, minutes=25)
        m5d = m5[(m5.index >= lo_t) & (m5.index < hi_t)]
        rand_side = 1 if rng.random() < 0.5 else -1
        for control, s in ((False, side_sig), (True, rand_side)):
            entry = after["open"].iloc[0]
            stop0 = fb.low if s > 0 else fb.high
            risk = (entry - stop0) * s
            if risk <= 0:
                continue
            for mode in MODES:
                stop = stop0
                best = entry
                px, why = after["close"].iloc[-1], "15:55"
                ema_exit_at = None
                for t, b in after.iterrows():
                    if ema_exit_at is not None and t >= ema_exit_at:
                        px, why = b.open, "ema"
                        break
                    hit = (b.low <= stop) if s > 0 else (b.high >= stop)
                    if hit:
                        px, why = (min(stop, b.open) if s > 0 else max(stop, b.open)), "stop"
                        break
                    # at each M5 close (last minute of the bar) update the trailing rule
                    if t.minute % 5 == 4:
                        bar_t = t.floor("5min")
                        if bar_t in m5d.index:
                            bar = m5d.loc[bar_t]
                            if mode == "T1_ema_close" and (bar.close - bar.ema) * s < 0:
                                ema_exit_at = bar_t + pd.Timedelta(minutes=5)
                            elif mode == "T2_atr2_chandelier":
                                best = max(best, bar.close) if s > 0 else min(best, bar.close)
                                cand = best - s * 2 * bar.atr
                                stop = max(stop, cand) if s > 0 else min(stop, cand)
                            elif mode == "T3_prev_candle":
                                cand = bar.low if s > 0 else bar.high
                                stop = max(stop, cand) if s > 0 else min(stop, cand)
                gross = (px - entry) * s
                rows.append(
                    {
                        "day": pd.Timestamp(day),
                        "mode": mode,
                        "control": control,
                        "side": s,
                        "r": (gross - cost) / risk,
                        "gross_r": gross / risk,
                        "pct": (gross - cost) / entry,
                        "why": why,
                    }
                )
    return pd.DataFrame(rows)


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(61)
    res: dict[str, Any] = {
        "round": 61,
        "claim": {"n": 1448, "win": 0.57, "pf": 1.29, "total": "+982 %", "max_dd": "19.7 %", "period": "2019-2026"},
    }
    nq = day_trades(load_m1("NSXUSD", [2022, 2023, 2024, 2025]), COSTS["US100"].round_trip, rng)
    nq["year"] = nq["day"].dt.year
    real, ctrl = nq[~nq.control], nq[nq.control]
    train = real[real.year <= 2023]
    table: dict[str, dict[str, Any]] = {
        m: {"train": stats(g.r.to_numpy()), "gross_train_mean": float(g.gross_r.mean())}
        for m, g in train.groupby("mode")
    }
    best = max(table, key=lambda m: table[m]["train"]["mean_r"])
    pick = real[real["mode"] == best]
    val, test = pick[pick.year == 2024], pick[pick.year == 2025]
    tv, tt = stats(val.r.to_numpy()), stats(test.r.to_numpy())
    ok = bool(
        tv.get("mean_r", -1) > 0
        and tt.get("n", 0) >= 100
        and tt["mean_r"] > 0
        and tt["p"] < 0.05
        and (tt["without_top5"] or -1) > 0
    )
    suspect = bool(tt.get("n") and ((tt["pf"] or 0) > 2 or tt["win"] > 0.7))
    res |= {
        "train": table,
        "pick": best,
        "validation_2024": tv,
        "test_2025": tt,
        "passes": ok and not suspect,
        "suspect": suspect,
        "cost_pts": COSTS["US100"].round_trip,
        "all_years_by_mode": {
            m: {str(y): stats(g2.r.to_numpy()) for y, g2 in g.groupby("year")} for m, g in real.groupby("mode")
        },
        "gross_all_by_mode": {m: float(g.gross_r.mean()) for m, g in real.groupby("mode")},
        "random_side_control": {m: stats(g.r.to_numpy()) for m, g in ctrl.groupby("mode")},
        "pct_per_trade_all": {
            m: {
                "mean_pct": float(g.pct.mean() * 100),
                "win": float((g.pct > 0).mean()),
                "pf": float(g.pct[g.pct > 0].sum() / -g.pct[g.pct < 0].sum()),
            }
            for m, g in real.groupby("mode")
        },
    }
    sp = day_trades(load_m1("SPXUSD", [2025]), COSTS["US500"].round_trip, rng)
    sp = sp[(~sp.control) & (sp["mode"] == best)]
    res["us500_2025_display"] = stats(sp.r.to_numpy())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    nq.to_pickle(OUT / "trades.pkl")
    return res


if __name__ == "__main__":
    r = run()
    print(
        json.dumps(
            {
                k: r[k]
                for k in (
                    "pick",
                    "train",
                    "validation_2024",
                    "test_2025",
                    "passes",
                    "suspect",
                    "gross_all_by_mode",
                    "pct_per_trade_all",
                    "random_side_control",
                    "us500_2025_display",
                )
            },
            indent=1,
            default=str,
        )
    )
