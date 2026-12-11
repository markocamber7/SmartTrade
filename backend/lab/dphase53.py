"""Round 53: the "D-phase" system of Nikola Kosanović (Smart Money Balkan) on gold, pre-registered in EXPERIMENTS.md.

Our mechanical reading of the lesson (weekly, daily and quarterly cycle in D-phase, CISD entry on M5):
- time in New York, day 18:00 -> 18:00, quarters Q1 18-00, Q2 00-06, Q3 06-12, Q4 12-18;
- weekly bullish D-phase: last week's low on Thu/Fri and last week closed above its mid-range; target last week's high;
- daily bullish D-phase (Tue-Fri): yesterday took the low of the day before and closed above its open; target
  yesterday's high;
- the quarter before the entry quarter (Q1 -> Q2, Q2 -> Q3) made the low of the day; CISD = first M5 close above the
  open of the bearish run that made that low; long next open, SL low of day, TP daily target (>= 1.5 R), exit 16:00 NY.
Bearish is the mirror image. SMT is left out (no silver/platinum M1 data).

    PYTHONPATH=. python -m lab.dphase53
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.costs import COSTS
from engine.data import load_m1
from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "dphase53"
SYM = "XAUUSD"
NY = "America/New_York"
MIN_RR = 1.5
EXIT_HOUR = 16
VARIANTS = {"V1_tjedni_dnevni_kvartal": ("w", "d"), "V2_dnevni_kvartal": ("d",), "V3_tjedni_kvartal": ("w",)}
ALPHA = 0.05 / len(VARIANTS)
SPLIT = pd.Timestamp("2024-01-01")


def prepare(m1: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ny = m1.index.tz_convert(NY).tz_localize(None)
    shifted = ny + pd.Timedelta(hours=6)  # 18:00 NY -> 00:00 of the session day
    m1 = m1.copy()
    m1["ny"] = ny
    m1["sday"] = shifted.normalize()
    m1["q"] = shifted.hour // 6 + 1
    m1 = m1[m1["sday"].dt.dayofweek < 5]
    g = m1.groupby("sday")
    day = pd.DataFrame(
        {
            "open": g["open"].first(),
            "high": g["high"].max(),
            "low": g["low"].min(),
            "close": g["close"].last(),
            "t_low": g["low"].idxmin(),
            "t_high": g["high"].idxmax(),
        }
    )
    day = day[g.size() > 600]  # drop holiday stubs
    day["dow"] = day.index.dayofweek
    day["week"] = day.index.to_period("W-SUN")
    wg = day.groupby("week")
    week = pd.DataFrame(
        {
            "open": wg["open"].first(),
            "high": wg["high"].max(),
            "low": wg["low"].min(),
            "close": wg["close"].last(),
        }
    )
    week["low_dow"] = wg.apply(lambda x: int(x["dow"].loc[x["low"].idxmin()]))
    week["high_dow"] = wg.apply(lambda x: int(x["dow"].loc[x["high"].idxmax()]))
    return m1, day, week


def bias(day: pd.DataFrame, week: pd.DataFrame, d: pd.Timestamp) -> dict[str, dict[str, Any] | None]:
    """Weekly and daily D-phase for session day d (None when not in D-phase)."""
    out: dict[str, dict[str, Any] | None] = {"w_long": None, "w_short": None, "d_long": None, "d_short": None}
    pos = day.index.get_loc(d)
    if pos >= 2 and day["dow"].iloc[pos] != 0:
        y, yy = day.iloc[pos - 1], day.iloc[pos - 2]
        if y["low"] < yy["low"] and y["close"] > y["open"]:
            out["d_long"] = {"target": float(y["high"]), "invalid": float(y["low"])}
        if y["high"] > yy["high"] and y["close"] < y["open"]:
            out["d_short"] = {"target": float(y["low"]), "invalid": float(y["high"])}
    wk = day["week"].iloc[pos]
    wpos = week.index.get_loc(wk)
    if wpos >= 1:
        p = week.iloc[wpos - 1]
        mid = (p["high"] + p["low"]) / 2
        if p["low_dow"] in (3, 4) and p["close"] > mid:
            out["w_long"] = {"target": float(p["high"]), "invalid": float(p["low"])}
        if p["high_dow"] in (3, 4) and p["close"] < mid:
            out["w_short"] = {"target": float(p["low"]), "invalid": float(p["high"])}
    return out


def _m5(x: pd.DataFrame) -> pd.DataFrame:
    g = x.resample("5min", label="left", closed="left")
    out = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    ).dropna()
    out["q"] = x["q"].resample("5min", label="left", closed="left").first().reindex(out.index)
    return out


def cisd_entry(m5: pd.DataFrame, qe: int, direction: int, rng: np.random.Generator | None) -> dict[str, Any] | None:
    """Previous quarter made the day's extreme; first M5 close through the CISD level in quarter qe."""
    before = m5[m5["q"] < qe]
    inq = m5[m5["q"] == qe]
    if before.empty or inq.empty:
        return None
    ext_i = before["low"].idxmin() if direction > 0 else before["high"].idxmax()
    if int(before.at[ext_i, "q"]) != qe - 1:
        return None
    ext = float(before.at[ext_i, "low"] if direction > 0 else before.at[ext_i, "high"])
    # bearish (bullish for shorts) run that made the extreme
    upto = before.loc[:ext_i]
    against = (upto["close"] < upto["open"]) if direction > 0 else (upto["close"] > upto["open"])
    k = len(upto) - 1
    while k > 0 and bool(against.iloc[k - 1]):
        k -= 1
    level = float(upto["open"].iloc[k])
    if rng is not None:  # control: random bar of the same quarter, same extreme/SL/TP
        j = int(rng.integers(0, max(1, len(inq) - 1)))
        if (inq["low"].iloc[: j + 1].min() < ext) if direction > 0 else (inq["high"].iloc[: j + 1].max() > ext):
            return None
        return {"i": inq.index[j], "stop": ext}
    for j in range(len(inq) - 1):
        bar = inq.iloc[j]
        if (bar["low"] < ext) if direction > 0 else (bar["high"] > ext):
            return None  # new extreme in the entry quarter: the previous quarter no longer made it
        if (bar["close"] > level) if direction > 0 else (bar["close"] < level):
            return {"i": inq.index[j], "stop": ext}
    return None


def smt_ok(m5p: pd.DataFrame | None, qe: int, direction: int) -> bool:
    """SMT: the partner did NOT make its day extreme in the quarter before the entry (ours did)."""
    if m5p is None:
        return False
    before = m5p[m5p["q"] < qe]
    if before.empty:
        return False
    i = before["low"].idxmin() if direction > 0 else before["high"].idxmax()
    return int(before.at[i, "q"]) < qe - 1


def trade(
    m1d: pd.DataFrame, sig: dict[str, Any], direction: int, target: float, sym: str = SYM
) -> dict[str, Any] | None:
    c = COSTS[sym]
    after = m1d[m1d.index >= sig["i"] + pd.Timedelta(minutes=5)]
    if after.empty:
        return None
    o = float(after["open"].iloc[0])
    entry = o + c.spread + c.slippage if direction > 0 else o - c.slippage
    stop = sig["stop"]
    risk = (entry - stop) if direction > 0 else (stop + c.spread - entry)
    if risk <= 0:
        return None
    reward = (target - entry) if direction > 0 else (entry - (target + c.spread))
    if reward / risk < MIN_RR:
        return None
    for ts, b in after.iterrows():
        if b["ny"].hour >= EXIT_HOUR and b["ny"].hour < 18:
            px = b["open"] if direction > 0 else b["open"] + c.spread
            return {"t": ts, "r": float(((px - entry) if direction > 0 else (entry - px)) / risk), "exit": "time"}
        if direction > 0:
            if b["low"] <= stop:
                return {"t": ts, "r": float((stop - c.slippage - entry) / risk), "exit": "sl"}
            if b["high"] >= target:
                return {"t": ts, "r": float((target - entry) / risk), "exit": "tp"}
        else:
            if b["high"] + c.spread >= stop + c.spread:
                return {"t": ts, "r": float((entry - (stop + c.spread + c.slippage)) / risk), "exit": "sl"}
            if b["low"] + c.spread <= target + c.spread:
                return {"t": ts, "r": float((entry - (target + c.spread)) / risk), "exit": "tp"}
    px = float(after["close"].iloc[-1])
    return {"t": after.index[-1], "r": float(((px - entry) if direction > 0 else (entry - px - c.spread)) / risk),
            "exit": "eod"}  # fmt: skip


def run_variant(m1: pd.DataFrame, day: pd.DataFrame, week: pd.DataFrame, need: tuple[str, ...],
                control: bool = False, sym: str = SYM,
                partner: pd.DataFrame | None = None) -> list[dict[str, Any]]:  # fmt: skip
    rng = np.random.default_rng(53) if control else None
    rows = []
    by_day = dict(tuple(m1.groupby("sday")))
    by_day_p = dict(tuple(partner.groupby("sday"))) if partner is not None else {}
    for d in day.index[2:]:
        b = bias(day, week, d)
        m1d = by_day.get(d)
        if m1d is None:
            continue
        m5 = _m5(m1d)
        for direction, side in ((1, "long"), (-1, "short")):
            got = [b[f"{n}_{side}"] for n in need]
            phases = [p for p in got if p is not None]
            if len(phases) < len(got):
                continue
            target = phases[-1]["target"] if "d" in need else phases[0]["target"]  # daily draw when present
            for qe in (2, 3):
                sig = cisd_entry(m5, qe, direction, rng)
                if sig is None:
                    continue
                if partner is not None:
                    pd_ = by_day_p.get(d)
                    if not smt_ok(_m5(pd_) if pd_ is not None else None, qe, direction):
                        continue
                pre = m1d[m1d.index < sig["i"] + pd.Timedelta(minutes=5)]
                if direction > 0 and (pre["high"].max() >= target):
                    break  # draw already reached
                if direction < 0 and (pre["low"].min() <= target):
                    break
                if "w" in need:
                    w = b[f"w_{side}"]
                    assert w is not None
                    wk = m1[(m1["sday"] >= d - pd.Timedelta(days=int(d.dayofweek))) & (m1.index < sig["i"])]
                    if (wk["low"].min() < w["invalid"]) if direction > 0 else (wk["high"].max() > w["invalid"]):
                        break
                t = trade(m1d, sig, direction, target, sym)
                if t:
                    rows.append({**t, "day": str(d.date()), "dir": side, "q": qe})
                break  # one trade per day and direction
    return rows


def evaluate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"n": 0, "pass": False}
    df = pd.DataFrame(rows)
    r = df["r"].to_numpy()
    t = pd.to_datetime(df["t"]).dt.tz_localize(None)
    h1, h2 = r[t < SPLIT], r[t >= SPLIT]
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    no5 = float(np.sort(r)[:-5].mean()) if len(r) > 5 else float("nan")
    p = float(p_value_positive_mean(r))
    res = {
        "n": int(len(r)),
        "per_month": round(len(r) / 48, 2),
        "mean_r": round(float(r.mean()), 3),
        "win": round(float((r > 0).mean()), 3),
        "pf": round(float(wins / losses), 2) if losses else None,
        "p": round(p, 4),
        "h1": round(float(h1.mean()), 3) if len(h1) else None,
        "h2": round(float(h2.mean()), 3) if len(h2) else None,
        "no_top5": round(no5, 3),
        "long_n": int((df["dir"] == "long").sum()),
        "exits": df["exit"].value_counts().to_dict(),
    }
    res["pass"] = bool(
        len(r) >= 100 and r.mean() > 0 and p < ALPHA and len(h1) and h1.mean() > 0 and len(h2) and h2.mean() > 0
        and no5 > 0
    )  # fmt: skip
    return res


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    m1, day, week = prepare(load_m1(SYM))
    rep: dict[str, Any] = {"round": 53, "symbol": SYM, "alpha": ALPHA, "variants": {}}
    for name, need in VARIANTS.items():
        res = evaluate(run_variant(m1, day, week, need))
        ctrl = evaluate(run_variant(m1, day, week, need, control=True))
        res["control_random_entry"] = {k: ctrl.get(k) for k in ("n", "mean_r", "win", "p")}
        res["beats_control"] = bool(res.get("n") and ctrl.get("n") and res["mean_r"] > ctrl["mean_r"])
        rep["variants"][name] = res
        print(name, json.dumps(res), flush=True)
    rep["passed"] = [k for k, v in rep["variants"].items() if v["pass"] and v["beats_control"]]
    (OUT / "report.json").write_text(json.dumps(rep, indent=2, default=str))
    return rep


if __name__ == "__main__":
    run()
