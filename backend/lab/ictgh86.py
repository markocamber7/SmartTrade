"""Round 86: ICT repos from the GitHub topic "ict-concepts" — NQ strategy B (5m FVG in 15m FVG) and FvgGold EA.

Rules ported by hand from the READMEs (no third-party code is run). Pre-registered in docs/EXPERIMENTS.md.
PYTHONPATH=. python -m lab.ictgh86
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.vp84 import control

OUT = Path(__file__).resolve().parent / "output" / "ictgh86"
NY = "America/New_York"
DAY = 86_400 * 10**9


def bars(m1: pd.DataFrame, freq: str) -> pd.DataFrame:
    b = m1.resample(freq, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}
    )
    return b.dropna()


def fvgs(b: pd.DataFrame, minutes: int, max_age_days: float, side: int = 1) -> pd.DataFrame:
    """Bull (side 1) or bear FVGs: bottom, top, t_known (close of 3rd candle), t_dead (first close through)."""
    h, lo, c = (b[k].to_numpy() for k in ("high", "low", "close"))
    tc = b.index.asi8 + minutes * 60 * 10**9
    rows = []
    for k in range(2, len(b)):
        if side > 0 and lo[k] > h[k - 2]:
            bot, top = h[k - 2], lo[k]
        elif side < 0 and h[k] < lo[k - 2]:
            bot, top = h[k], lo[k - 2]
        else:
            continue
        rows.append((bot, top, tc[k], k))
    df = pd.DataFrame(rows, columns=["bot", "top", "t_known", "k"])
    dead = np.full(len(df), np.iinfo(np.int64).max)
    for i, (bot, top, _, k) in enumerate(df.itertuples(index=False)):
        end = min(len(c), k + 1 + int(max_age_days * 1440 / minutes) + 5)
        seg = c[k + 1 : end]
        hit = np.flatnonzero(seg < bot) if side > 0 else np.flatnonzero(seg > top)
        if len(hit):
            dead[i] = tc[k + 1 + hit[0]]
    df["t_dead"] = dead
    df["t_exp"] = df.t_known + int(max_age_days * DAY)
    return df


def sim(h, lo, c, f, last, side, stop, tgt, be_dist=None, entry=None):
    """M1 exit: stop first on ties; optional break-even after +be_dist (from the next minute)."""
    be = False
    for j in range(f, last + 1):
        if (lo[j] <= stop) if side > 0 else (h[j] >= stop):
            return stop, j
        if (h[j] >= tgt) if side > 0 else (lo[j] <= tgt):
            return tgt, j
        if be_dist is not None and not be and ((h[j] - entry) if side > 0 else (entry - lo[j])) >= be_dist:
            stop, be = entry, True
    return c[last], last


# ---------------------------------------------------------------- S2: NQ strategy B


def s2_trades(m1u: pd.DataFrame, cost: float, cost_fut: float) -> tuple[pd.DataFrame, list]:
    m1 = m1u.tz_convert(NY)
    m1.index = m1.index.as_unit("ns")
    t1 = m1.index.asi8
    h1, l1, c1 = (m1[k].to_numpy() for k in ("high", "low", "close"))
    mins1 = np.asarray(m1.index.hour * 60 + m1.index.minute)
    b5, b15 = bars(m1, "5min"), bars(m1, "15min")
    f5, f15 = fvgs(b5, 5, 1.0), fvgs(b15, 15, 3.0)
    f5 = f5.sort_values("t_known").reset_index(drop=True)
    f15 = f15.sort_values("t_known").reset_index(drop=True)
    o5, h5, l5, c5 = (b5[k].to_numpy() for k in ("open", "high", "low", "close"))
    t5 = b5.index.asi8
    m5 = np.asarray(b5.index.hour * 60 + b5.index.minute)
    day5 = b5.index.normalize().asi8
    rows: list[dict[str, Any]] = []
    days_ctx: list[tuple] = []  # (day, list of candidate 5m bar indices, last M1 index) for the control
    busy_until = 0
    per_day: dict[int, int] = {}
    for i in np.flatnonzero((m5 >= 570) & (m5 <= 715)):
        if i + 1 >= len(t5) or day5[i + 1] != day5[i]:
            continue
        t_open, t_close = t5[i], t5[i] + 5 * 60 * 10**9
        if t_open < busy_until or per_day.get(day5[i], 0) >= 2:
            continue
        a, b = np.searchsorted(f5.t_known.to_numpy(), [t_open - DAY, t_open], side="right")
        cand = f5.iloc[a:b]
        cand = cand[(cand.t_dead > t_open) & (cand.t_exp >= t_open)]
        cand = cand[(l5[i] <= cand.top) & (c5[i] > cand.top)]
        if cand.empty:
            continue
        a15, b15_ = np.searchsorted(f15.t_known.to_numpy(), [t_close - 3 * DAY, t_close], side="right")
        act = f15.iloc[a15:b15_]
        act = act[(act.t_dead > t_close) & (act.t_exp >= t_close)]
        if act.empty:
            continue
        pick = None
        for r in cand.iloc[::-1].itertuples():
            if ((act.bot <= r.bot) & (r.top <= act.top + 5)).any():
                pick = r
                break
        if pick is None:
            continue
        t_in = t5[i + 1]
        f = int(np.searchsorted(t1, t_in))
        if f >= len(t1) or t1[f] != t_in:
            continue
        dayk = day5[i]
        last = int(np.flatnonzero((t1 >= dayk) & (t1 < dayk + DAY) & (mins1 <= 944))[-1])
        fill, stop = o5[i + 1], pick.bot - 2.0
        risk = fill - stop
        if risk <= 0 or last <= f:
            continue
        out, jx = sim(h1, l1, c1, f, last, 1, stop, fill + 2 * risk)
        g = out - fill
        rows.append(
            {
                "day": pd.Timestamp(dayk, tz=NY).tz_localize(None),
                "t": int(m5[i + 1]),
                "risk_pts": risk,
                "r": (g - cost) / risk,
                "r_fut": (g - cost_fut) / risk,
                "gross_r": g / risk,
            }
        )
        days_ctx.append((dayk, risk, last))
        per_day[dayk] = per_day.get(dayk, 0) + 1
        busy_until = t1[jx]
    ctrl_ctx = (t1, o5, t5, m5, day5, h1, l1, c1)
    return pd.DataFrame(rows), [days_ctx, ctrl_ctx, cost]


def s2_control(ctx: list, rng, n: int = 500) -> float:
    days_ctx, (t1, o5, t5, m5, day5, h1, l1, c1), cost = ctx
    means = []
    by_day = {d: np.flatnonzero((day5 == d) & (m5 >= 575) & (m5 <= 720)) for d in {x[0] for x in days_ctx}}
    for _ in range(n):
        rr = []
        for d, risk, last in days_ctx:
            idx = by_day[d]
            if not len(idx):
                continue
            j = int(rng.choice(idx))
            f = int(np.searchsorted(t1, t5[j]))
            if f >= last:
                continue
            fill = o5[j]
            out, _ = sim(h1, l1, c1, f, last, 1, fill - risk, fill + 2 * risk)
            rr.append((out - fill - cost) / risk)
        means.append(np.mean(rr))
    return float(np.percentile(means, 95))


# ---------------------------------------------------------------- S1: FvgGold EA (approximation)


def s1_trades(m1u: pd.DataFrame, cost: float) -> pd.DataFrame:
    m1 = m1u.tz_convert("UTC")
    m1.index = m1.index.as_unit("ns")
    t1 = m1.index.asi8
    h1, l1, c1 = (m1[k].to_numpy() for k in ("high", "low", "close"))
    b15 = bars(m1, "15min")
    hb = bars(m1, "1h")
    e50, e200 = hb.close.ewm(span=50, adjust=False).mean(), hb.close.ewm(span=200, adjust=False).mean()
    trend = np.sign(e50 - e200).to_numpy()
    th = hb.index.asi8 + 3600 * 10**9  # H1 close time
    h15, l15, c15 = (b15[k].to_numpy() for k in ("high", "low", "close"))
    tr = np.maximum(h15[1:] - l15[1:], np.maximum(abs(h15[1:] - c15[:-1]), abs(l15[1:] - c15[:-1])))
    atr = pd.Series(np.r_[np.nan, tr]).rolling(14).mean().to_numpy()
    t15c = b15.index.asi8 + 15 * 60 * 10**9
    mins = np.asarray(b15.index.hour * 60 + b15.index.minute) + 15  # minute of day at candle close
    kz = ((420, 600), (720, 960))
    rows: list[dict[str, Any]] = []
    busy_until = 0
    for k in range(2, len(b15)):
        tk = t15c[k]
        win = [w for w in kz if w[0] < mins[k] <= w[1]]
        if not win or tk < busy_until or np.isnan(atr[k]):
            continue
        kh = int(np.searchsorted(th, tk, side="right")) - 1
        if kh < 200:
            continue
        side = int(trend[kh])
        if side > 0 and l15[k] > h15[k - 2]:
            bot, top = h15[k - 2], l15[k]
            entry, stop = bot + 1.5, bot - 3.0
        elif side < 0 and h15[k] < l15[k - 2]:
            bot, top = h15[k], l15[k - 2]
            entry, stop = top - 1.5, top + 3.0
        else:
            continue
        risk = (entry - stop) * side
        tgt = entry + side * 1.5 * risk
        day0 = tk - (tk % DAY)
        kz_end = day0 + win[0][1] * 60 * 10**9
        day_end = day0 + 21 * 3600 * 10**9
        a = int(np.searchsorted(t1, tk))
        e = int(np.searchsorted(t1, kz_end))
        z = int(np.searchsorted(t1, day_end)) - 1
        if a >= e or z <= a:
            continue
        touch = (l1[a:e] <= entry) if side > 0 else (h1[a:e] >= entry)
        if not touch.any():
            continue
        f = a + int(np.argmax(touch))
        out, jx = sim(h1, l1, c1, f, z, side, stop, tgt, be_dist=0.5 * atr[k], entry=entry)
        g = (out - entry) * side
        out_m, _ = sim(h1, l1, c1, f, z, -side, entry + side * risk, entry - side * 1.5 * risk)
        rows.append(
            {
                "day": pd.Timestamp(day0).tz_localize(None),
                "side": side,
                "r": (g - cost) / risk,
                "gross_r": g / risk,
                "r_mirror": ((out_m - entry) * -side - cost) / risk,
            }
        )
        busy_until = t1[jx]
    return pd.DataFrame(rows)


def evaluate(x: pd.DataFrame, col: str = "r") -> dict[str, Any]:
    yr = pd.DatetimeIndex(x.day).year
    return {
        "all": stats(x[col].to_numpy()),
        "gross_mean": float(x.gross_r.mean()),
        "h1": stats(x[yr <= 2023][col].to_numpy()),
        "h2": stats(x[yr >= 2024][col].to_numpy()),
        "by_year": {
            int(y): {"n": int((yr == y).sum()), "mean": float(x[yr == y][col].mean())} for y in sorted(set(yr))
        },
    }


def passes(ev: dict[str, Any], ctrl: float) -> bool:
    st = ev["all"]
    return bool(
        st.get("n", 0) >= 100
        and st["mean_r"] > 0
        and st["p"] < 0.025
        and ev["h1"].get("n", 0)
        and ev["h1"]["mean_r"] > 0
        and ev["h2"].get("n", 0)
        and ev["h2"]["mean_r"] > 0
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] > ctrl
    )


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(86)
    yrs = [2022, 2023, 2024, 2025]
    res: dict[str, Any] = {"round": 86}
    s2, ctx = s2_trades(load_m1("NSXUSD", yrs), COSTS["US100"].round_trip, 1.0)
    ev = evaluate(s2)
    ev["fut_cost_1pt"] = stats(s2.r_fut.to_numpy())
    ev["median_risk_pts"] = float(s2.risk_pts.median())
    ev["control_p95"] = s2_control(ctx, rng)
    ev["pass"] = passes(ev, ev["control_p95"])
    res["S2_nq_strategy_b"] = ev
    s1 = s1_trades(load_m1("XAUUSD", yrs), COSTS["XAUUSD"].round_trip)
    ev1 = evaluate(s1)
    ev1["long"] = stats(s1[s1.side > 0].r.to_numpy())
    ev1["short"] = stats(s1[s1.side < 0].r.to_numpy())
    ev1["control_p95"] = control(s1.r.to_numpy(), s1.r_mirror.to_numpy(), rng)
    ev1["pass"] = passes(ev1, ev1["control_p95"])
    res["S1_fvggold"] = ev1
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    s2.to_csv(OUT / "s2_trades.csv", index=False)
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
