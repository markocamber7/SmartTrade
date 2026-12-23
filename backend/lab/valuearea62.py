"""Round 62: value area edge fade → POC (TikTok video), TPO profile. Pre-registered in docs/EXPERIMENTS.md.

PYTHONPATH=. python -m lab.valuearea62
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "valuearea62"
NY = "America/New_York"
STOPS = ("S1_1.5pt", "S2_1.5atr", "S3_half_va")


def profile(rth: pd.DataFrame, bin_size: float = 1.0) -> tuple[float, float, float] | None:
    """TPO profile from M1 bars: each minute adds one count to every bin it spans. Returns POC, VAL, VAH."""
    lo_b = np.floor(rth["low"].to_numpy() / bin_size).astype(int)
    hi_b = np.floor(rth["high"].to_numpy() / bin_size).astype(int)
    base = int(lo_b.min())
    counts = np.zeros(int(hi_b.max()) - base + 1)
    for a, b in zip(lo_b - base, hi_b - base, strict=True):
        counts[a : b + 1] += 1
    if counts.sum() == 0:
        return None
    poc = int(np.argmax(counts))
    lo = hi = poc
    total, acc = counts.sum(), counts[poc]
    while acc < 0.7 * total:
        up = counts[hi + 1] if hi + 1 < len(counts) else -1
        dn = counts[lo - 1] if lo - 1 >= 0 else -1
        if up >= dn:
            hi += 1
            acc += up
        else:
            lo -= 1
            acc += dn
    centre = lambda i: (base + i + 0.5) * bin_size  # noqa: E731
    return centre(poc), (base + lo) * bin_size, (base + hi + 1) * bin_size


def day_trades(m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    m5 = loc.resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    pc = m5["close"].shift(1)
    tr = pd.concat([m5.high - m5.low, (m5.high - pc).abs(), (m5.low - pc).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    rows: list[dict[str, Any]] = []
    prev_prof = None
    for day, d in loc.groupby(loc.index.date):
        rth = d.between_time("09:30", "15:59")
        if len(rth) < 300:
            prev_prof = None
            continue
        prof, prev_prof = prev_prof, profile(rth)
        if prof is None:
            continue
        poc, val, vah = prof
        o = rth["open"].iloc[0]
        if not (val < o < vah) or vah - val < 2:
            continue
        window = rth.between_time("09:30", "15:29")
        fill = None
        for t, b in window.iterrows():
            if b.low <= val:
                fill = (t, 1, val)
                break
            if b.high >= vah:
                fill = (t, -1, vah)
                break
        if fill is None:
            continue
        t0, s, entry = fill
        a = float(atr[atr.index <= t0].iloc[-1])
        dists = {"S1_1.5pt": 1.5, "S2_1.5atr": 1.5 * a, "S3_half_va": 0.5 * (vah - val)}
        rest = rth[rth.index >= t0]
        tgt_dist = abs(poc - entry)
        for control in (False, True):
            side = s if not control else (1 if rng.random() < 0.5 else -1)
            for name, dist in dists.items():
                stop = entry - side * dist
                tgt = entry + side * tgt_dist
                px, why = rest["close"].iloc[-1], "16:00"
                for k, (_, b) in enumerate(rest.iterrows()):
                    if (b.low <= stop) if side > 0 else (b.high >= stop):
                        px, why = stop, "stop"
                        break
                    # target cannot fill in the entry minute itself (unknown order inside the bar)
                    if k > 0 and ((b.high >= tgt) if side > 0 else (b.low <= tgt)):
                        px, why = tgt, "target"
                        break
                gross = (px - entry) * side
                rows.append(
                    {
                        "day": pd.Timestamp(day),
                        "stop": name,
                        "control": control,
                        "side": side,
                        "r": (gross - cost) / dist,
                        "gross_r": gross / dist,
                        "pct": (gross - cost) / entry,
                        "gross_pct": gross / entry,
                        "risk_pts": dist,
                        "tgt_pts": tgt_dist,
                        "why": why,
                    }
                )
    return pd.DataFrame(rows)


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(62)
    res: dict[str, Any] = {
        "round": 62,
        "claim": {"n": 3119, "total": "+342 % prije troškova (1 % rizika)", "period": "2019-2026", "stop": "1,5 boda"},
    }
    sp = day_trades(load_m1("SPXUSD", [2022, 2023, 2024, 2025]), COSTS["US500"].round_trip, rng)
    sp["year"] = sp["day"].dt.year
    real, ctrl = sp[~sp.control], sp[sp.control]
    train = real[real.year <= 2023]
    table: dict[str, dict[str, Any]] = {
        m: {"train": stats(g.r.to_numpy()), "gross_train_mean": float(g.gross_r.mean())}
        for m, g in train.groupby("stop")
    }
    best = max(table, key=lambda m: table[m]["train"]["mean_r"])
    pick = real[real["stop"] == best]
    val, test = pick[pick.year == 2024], pick[pick.year == 2025]
    tv, tt = stats(val.r.to_numpy()), stats(test.r.to_numpy())
    ok = bool(
        tv.get("mean_r", -1) > 0
        and tt.get("n", 0) >= 100
        and tt["mean_r"] > 0
        and tt["p"] < 0.05
        and (tt["without_top5"] or -1) > 0
    )
    tgt_closer = bool((test.tgt_pts < test.risk_pts).median()) if len(test) else False
    suspect = bool(tt.get("n") and ((tt["pf"] or 0) > 2 or (tt["win"] > 0.7 and not tgt_closer)))
    res |= {
        "train": table,
        "pick": best,
        "validation_2024": tv,
        "test_2025": tt,
        "passes": ok and not suspect,
        "suspect": suspect,
        "target_closer_than_stop_in_test": tgt_closer,
        "cost_pts": COSTS["US500"].round_trip,
        "median_risk_pts": {m: float(g.risk_pts.median()) for m, g in real.groupby("stop")},
        "median_target_pts": float(real.tgt_pts.median()),
        "all_years_by_stop": {
            m: {str(y): stats(g2.r.to_numpy()) for y, g2 in g.groupby("year")} for m, g in real.groupby("stop")
        },
        "gross_vs_net_pct_per_trade": {
            m: {"gross": float(g.gross_pct.mean() * 100), "net": float(g.pct.mean() * 100)}
            for m, g in real.groupby("stop")
        },
        "random_side_control": {
            m: {**stats(g.r.to_numpy()), "gross_pct": float(g.gross_pct.mean() * 100)} for m, g in ctrl.groupby("stop")
        },
        "exits": {m: g.why.value_counts().to_dict() for m, g in real.groupby("stop")},
    }
    nq = day_trades(load_m1("NSXUSD", [2025]), COSTS["US100"].round_trip, rng)
    nq = nq[(~nq.control) & (nq["stop"] == best)]
    res["nas100_2025_display"] = stats(nq.r.to_numpy())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    sp.to_pickle(OUT / "trades.pkl")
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
                    "median_risk_pts",
                    "median_target_pts",
                    "gross_vs_net_pct_per_trade",
                    "random_side_control",
                    "exits",
                    "nas100_2025_display",
                )
            },
            indent=1,
            default=str,
        )
    )
