"""Round 63: 3-min VWAP-cross entry, EMA-cross exit (TikTok / RoboQuant video), pre-registered in EXPERIMENTS.md.

PYTHONPATH=. python -m lab.emavwap63
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "emavwap63"
NY = "America/New_York"
EMAS = (4, 9, 11)
MAX_TRADES = 3


def _m3(m1: pd.DataFrame) -> pd.DataFrame:
    return (
        m1.resample("3min", label="left", closed="left")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
        .dropna()
    )


def day_trades(m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    m3 = _m3(loc)
    emas = {e: m3["close"].ewm(span=e, adjust=False).mean() for e in EMAS}
    rows: list[dict[str, Any]] = []
    for day, d in loc.groupby(loc.index.date):
        sess = d.between_time("09:30", "15:59")
        if len(sess) < 300:
            continue
        tp = (sess.high + sess.low + sess.close) / 3
        vwap1 = tp.expanding().mean()  # time-weighted VWAP (no volume in HistData)
        b = m3[(m3.index.date == day)].between_time("09:30", "15:57")
        if len(b) < 100:
            continue
        # VWAP value at each 3-min bar close = VWAP of the last M1 minute inside it
        vw = vwap1.reindex(b.index + pd.Timedelta(minutes=2), method="ffill").to_numpy()
        o, c = b.open.to_numpy(), b.close.to_numpy()
        tmin = (b.index.hour * 60 + b.index.minute).to_numpy()
        above = c > vw
        for e in EMAS:
            em = emas[e].reindex(b.index).to_numpy()
            for control in (False, True):
                n_tr, i = 0, 1
                while i < len(b) - 1 and n_tr < MAX_TRADES:
                    if tmin[i] > 15 * 60 + 45 or np.isnan(vw[i]) or np.isnan(vw[i - 1]):
                        i += 1
                        continue
                    sig = 1 if (above[i] and not above[i - 1]) else -1 if (above[i - 1] and not above[i]) else 0
                    if sig == 0:
                        i += 1
                        continue
                    s = (1 if rng.random() < 0.5 else -1) if control else sig
                    ei, entry = i + 1, o[i + 1]
                    j = ei
                    px = c[-1]
                    xi = len(b) - 1
                    while j < len(b):
                        if (c[j] - em[j]) * s < 0 and j + 1 < len(b):
                            px, xi = o[j + 1], j + 1
                            break
                        j += 1
                    gross = (px - entry) * s
                    net = gross - cost
                    rows.append(
                        {
                            "day": pd.Timestamp(day),
                            "ema": e,
                            "control": control,
                            "side": s,
                            "pct": net / entry * 100,
                            "gross_pct": gross / entry * 100,
                            "bars": xi - ei,
                        }
                    )
                    n_tr += 1
                    if net > 0:
                        break
                    i = xi
    return pd.DataFrame(rows)


def _pct_stats(x: np.ndarray) -> dict[str, Any]:
    s = stats(x)
    if s.get("n"):
        s = {"mean_pct" if k == "mean_r" else k: v for k, v in s.items()}
    return s


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(63)
    res: dict[str, Any] = {
        "round": 63,
        "claim": {"sharpe": "1.3-1.5", "win": 0.56, "pf": 1.8, "param_sets": 2520, "income": "45k/month"},
        "cost_pts": COSTS["US500"].round_trip,
    }
    sp = day_trades(load_m1("SPXUSD", [2022, 2023, 2024, 2025]), COSTS["US500"].round_trip, rng)
    sp["year"] = sp["day"].dt.year
    real, ctrl = sp[~sp.control], sp[sp.control]
    train = real[real.year <= 2023]
    table: dict[str, dict[str, Any]] = {
        str(e): {"train": _pct_stats(g.pct.to_numpy()), "gross_train_mean_pct": float(g.gross_pct.mean())}
        for e, g in train.groupby("ema")
    }
    best = max(table, key=lambda k: table[k]["train"]["mean_pct"])
    pick = real[real["ema"] == int(best)]
    tv = _pct_stats(pick[pick.year == 2024].pct.to_numpy())
    tt = _pct_stats(pick[pick.year == 2025].pct.to_numpy())
    ok = bool(
        tv.get("mean_pct", -1) > 0
        and tt.get("n", 0) >= 100
        and tt["mean_pct"] > 0
        and tt["p"] < 0.05
        and (tt["without_top5"] or -1) > 0
    )
    suspect = bool(tt.get("n") and ((tt["pf"] or 0) > 2 or tt["win"] > 0.7))
    res |= {
        "train": table,
        "pick_ema": int(best),
        "validation_2024": tv,
        "test_2025": tt,
        "passes": ok and not suspect,
        "suspect": suspect,
        "by_year_by_ema": {
            str(e): {str(y): _pct_stats(g2.pct.to_numpy()) for y, g2 in g.groupby("year")}
            for e, g in real.groupby("ema")
        },
        "gross_mean_pct_by_ema": {str(e): float(g.gross_pct.mean()) for e, g in real.groupby("ema")},
        "random_side_control": {str(e): _pct_stats(g.pct.to_numpy()) for e, g in ctrl.groupby("ema")},
        "random_side_gross_mean_pct": {str(e): float(g.gross_pct.mean()) for e, g in ctrl.groupby("ema")},
        "trades_per_day": float(pick.groupby("day").size().mean()),
    }
    nq = day_trades(load_m1("NSXUSD", [2025]), COSTS["US100"].round_trip, rng)
    nq = nq[(~nq.control) & (nq["ema"] == int(best))]
    res["nas100_2025_display"] = _pct_stats(nq.pct.to_numpy())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    sp.to_pickle(OUT / "trades.pkl")
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
