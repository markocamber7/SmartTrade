"""Round 58: manual port of Byte-Ventures/claude-trader confluence scorer (1h, long-only).

The third-party code is NOT executed. Rules were re-implemented from its
signal_scorer.py, indicators/*.py, position_sizer.py and backtest/backtester.py,
using its default parameters. See docs/EXPERIMENTS.md (Krug 58).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import freqtrade52 as FT

OUT = Path(__file__).resolve().parent / "output" / "claudetrader58"
THRESHOLD = 60
SIDE_COST = 0.001 + 0.0002
MACD_INTERVAL_MULT = 0.75  # ONE_HOUR
MACD_STATIC_SCALE = 150.0  # ONE_HOUR fallback


def _wilder(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(alpha=1.0 / n, adjust=False).mean()


def daily_trend(df: pd.DataFrame) -> np.ndarray:
    """Previous completed UTC day EMA9/21 trend (+1/0/-1) mapped onto each bar."""
    dc = df["close"].resample("1D").last().dropna()
    g = (dc.ewm(span=9, adjust=False).mean() / dc.ewm(span=21, adjust=False).mean() - 1) * 100
    t = pd.Series(np.where(g > 1.0, 1, np.where(g < -1.0, -1, 0)), index=g.index).shift(1)
    return t.reindex(df.index.floor("1D")).fillna(0).to_numpy()


def scores(df: pd.DataFrame, htf: np.ndarray | None = None,
           boost: int = 20, penalty: int = 30) -> pd.DataFrame:
    """Per-bar composite score as SignalScorer.calculate_score (no sentiment; HTF optional)."""
    c, h, lo, v = df["close"], df["high"], df["low"], df["volume"]
    # RSI
    d = c.diff()
    ag = _wilder(d.where(d > 0, 0.0), 14)
    al = _wilder(-d.where(d < 0, 0.0), 14)
    rsi = 100 - 100 / (1 + ag / al.replace(0, np.inf))
    r = rsi.to_numpy()
    rs = np.zeros(len(r))
    rs = np.where(r <= 35, 1.0, rs)
    rs = np.where((r > 35) & (r < 45), 0.3 + 0.4 * (45 - r) / 10, rs)
    rs = np.where((r > 55) & (r < 65), -0.3 - 0.4 * (r - 55) / 10, rs)
    rs = np.where(r >= 65, -1.0, rs)
    rs = np.where(np.isnan(r), 0.0, rs)
    # ATR
    pc = c.shift(1)
    tr = pd.concat([h - lo, (h - pc).abs(), (lo - pc).abs()], axis=1).max(axis=1)
    atr = _wilder(tr, 14)
    atr_pct = atr / c * 100
    # MACD with dynamic scale
    ml = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    sl_ = ml.ewm(span=9, adjust=False).mean()
    hist = ml - sl_
    recent_ok = (atr_pct.rolling(14).min() > 0) & atr_pct.rolling(14).count().eq(14)
    dyn = np.minimum(50.0 / atr_pct * MACD_INTERVAL_MULT, 1000.0)
    scale = np.where(recent_ok & (atr_pct >= 0.1), dyn, MACD_STATIC_SCALE)
    hn = (hist / c * scale).to_numpy()
    base = np.clip(hn, -0.8, 0.8)
    rel = np.where(ml > sl_, 0.2, np.where(ml < sl_, -0.2, 0.0))
    ms = np.clip(base + rel, -1, 1)
    ms = np.where(np.abs(hn) < 0.1, 0.0, ms)
    # Bollinger %B (rolling std ddof=1)
    mid = c.rolling(20).mean()
    sd = c.rolling(20).std()
    up, dn = mid + 2 * sd, mid - 2 * sd
    bw = up - dn
    pb = np.where(bw.abs() < 1e-10, 0.5, (c - dn) / bw)
    bs = np.zeros(len(pb))
    bs = np.where(pb < 0.35, 0.3 + 0.5 * (0.35 - pb) / 0.35, bs)
    bs = np.where(pb > 0.65, -0.3 - 0.5 * (pb - 0.65) / 0.35, bs)
    bs = np.where(pb <= 0, 1.0, bs)
    bs = np.where(pb >= 1, -1.0, bs)
    bs = np.where(np.isnan(pb), 0.0, bs)
    # EMA 9/21
    ef, es = c.ewm(span=9, adjust=False).mean(), c.ewm(span=21, adjust=False).mean()
    above = (ef > es).to_numpy()
    prev_above = np.concatenate([[False], above[:-1]])
    xup, xdn = above & ~prev_above, ~above & prev_above
    gap = ((ef - es) / es * 100).to_numpy()
    pgap = np.concatenate([[np.nan], gap[:-1]])
    widen = np.abs(gap) > np.abs(pgap)
    es_ = np.where(gap > 0, np.minimum(0.8, gap / 2), np.maximum(-0.8, gap / 2))
    es_ = np.where(widen, es_, es_ * 0.5)
    es_ = np.where(np.abs(gap) < 0.3, 0.0, es_)
    es_ = np.where(np.isnan(pgap), 0.0, es_)
    es_ = np.where(xup, 1.0, np.where(xdn, -1.0, es_))

    rsi_sc = (rs * 25).astype(int)
    macd_sc = (ms * 25).astype(int)
    bb_sc = (bs * 20).astype(int)
    ema_sc = (es_ * 15).astype(int)
    # momentum mode: RSI > 60 for 3 candles
    mom = (rsi > 60).rolling(3).sum().eq(3).to_numpy()
    strength = np.minimum(1.0, np.abs(gap) / 5.0)
    strength = np.where((ef.to_numpy() >= 1) & (es.to_numpy() >= 1), strength, 0.0)
    keep = 1 - 0.5 * strength
    prelim = rsi_sc + macd_sc + bb_sc + ema_sc
    adj = mom & (prelim > 0)
    rsi_sc = np.where(adj & (rsi_sc < 0), (rsi_sc * keep).astype(int), rsi_sc)
    bb_sc = np.where(adj & (bb_sc < 0), (bb_sc * keep).astype(int), bb_sc)
    total = (rsi_sc + macd_sc + bb_sc + ema_sc).astype(int)
    # volume
    vr = np.round((v / v.rolling(20).mean()).to_numpy(), 2)
    sign = np.sign(total)
    vboost = np.where(vr > 3.0, (np.abs(total) * 0.30).astype(int),
                      np.where(vr > 1.5, (np.abs(total) * 0.20).astype(int), 0))
    total = total + sign * vboost
    total = np.where((vr < 0.7) & (vr <= 1.5), total - sign * 10, total).astype(int)
    total = np.where(np.isnan(vr), (rsi_sc + macd_sc + bb_sc + ema_sc), total).astype(int)
    # trend filter
    trend = np.where(gap > 1.0, 1, np.where(gap < -1.0, -1, 0))
    extreme = (r < 25) | (r > 75)
    stable = (c > c.rolling(12).min()).to_numpy()
    skip = extreme & stable
    conf = np.abs(total) / 100
    pen = (20 * (1 - conf * 0.5)).astype(int)
    total = np.where(~skip & (total > 0) & (trend == -1), total - pen, total)
    # NB: the original applies the bullish-trend relief only outside extreme-RSI branches
    total = np.where(~extreme & (total < 0) & (trend == 1), total + pen, total)
    if htf is not None:
        hadj = np.where(total > 0, np.where(htf == 1, boost, np.where(htf == -1, -penalty, 0)),
                        np.where(total < 0, np.where(htf == -1, -boost,
                                                     np.where(htf == 1, penalty, 0)), 0))
        total = total + hadj
    # ADX multiplier
    um, dm = h - h.shift(1), lo.shift(1) - lo
    pdm = um.where((um > dm) & (um > 0), 0.0)
    mdm = dm.where((dm > um) & (dm > 0), 0.0)
    str_ = _wilder(tr, 14)
    pdi = (_wilder(pdm, 14) / str_ * 100).where(str_ > 0, 0.0)
    mdi = (_wilder(mdm, 14) / str_ * 100).where(str_ > 0, 0.0)
    dsum = pdi + mdi
    dx = ((pdi - mdi).abs() / dsum * 100).where(dsum > 0, 0.0)
    adx = _wilder(dx, 14).to_numpy()
    mult = np.where(adx < 20, 0.5, np.where(adx < 25, 0.75, np.where(adx <= 40, 1.0, 1.1)))
    total = (total * mult).astype(int)
    total = np.clip(total, -100, 100)
    out = pd.DataFrame({"score": total, "atr": atr.to_numpy()}, index=df.index)
    out.iloc[:26] = np.nan
    return out


def simulate(df: pd.DataFrame, sc: pd.DataFrame, cost: float,
             entries: np.ndarray | None = None) -> pd.DataFrame:
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    s, atr = sc["score"].to_numpy(), sc["atr"].to_numpy()
    buy = (s >= THRESHOLD) if entries is None else entries
    sell = s <= -THRESHOLD
    idx = df.index
    rows: list[dict[str, Any]] = []
    i, n = 26, len(df)
    while i < n - 1:
        if not buy[i] or np.isnan(atr[i]):
            i += 1
            continue
        e = o[i + 1]
        stop = e - max(1.5 * atr[i], 0.015 * c[i])
        tp = e + 2.0 * atr[i]
        j, px, why = i + 1, None, "end"
        while j < n:
            if lo[j] <= stop:
                px, why = min(stop, o[j]), "stop"
                break
            if h[j] >= tp:
                px, why = max(tp, o[j]), "tp"
                break
            if sell[j] and j + 1 < n:
                px, why = o[j + 1], "signal"
                j += 1
                break
            j += 1
        if px is None:
            j, px = n - 1, c[n - 1]
        ret = (px * (1 - cost)) / (e * (1 + cost)) - 1
        rows.append({"t": idx[i + 1], "ret": ret, "reason": why, "bars": j - i - 1})
        i = j
    return pd.DataFrame(rows)


def run(variant: str = "A") -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    alpha = 0.05 if variant == "A" else 0.025
    rng = np.random.default_rng(58)
    res: dict[str, Any] = {}
    allc, allz, ctrl = [], [], []
    for sym in FT.PAIRS:
        df = FT.resample(FT.load_m1(sym), "1h")
        df = df[(df.index >= FT.START) & (df.index < FT.END)]
        sc = scores(df, daily_trend(df) if variant == "B" else None)
        tc = simulate(df, sc, SIDE_COST)
        tz = simulate(df, sc, 0.0)
        tc["sym"], tz["sym"] = sym, sym
        allc.append(tc)
        allz.append(tz)
        res[sym] = {"cost": FT.evaluate(tc, alpha), "zero_cost": FT.evaluate(tz, alpha)}
        p = len(tc) / max(1, len(df))
        means = []
        for _ in range(20):
            ent = rng.random(len(df)) < p
            rt = simulate(df, sc, SIDE_COST, ent)
            if len(rt):
                means.append(float(rt["ret"].mean()))
        ctrl.extend(means)
        res[sym]["random_control_mean_pct"] = round(float(np.mean(means)) * 100, 4) if means else None
        print(sym, json.dumps(res[sym]["cost"], default=str), flush=True)
    pc, pz = pd.concat(allc), pd.concat(allz)
    res["pooled"] = {"cost": FT.evaluate(pc, alpha), "zero_cost": FT.evaluate(pz, alpha),
                     "random_control_mean_pct": round(float(np.mean(ctrl)) * 100, 4) if ctrl else None}
    res["pooled"]["cost"]["by_year_pct"] = {
        str(k): round(float(g.mean()) * 100, 3)
        for k, g in pc.groupby(pd.to_datetime(pc["t"]).dt.year)["ret"]}
    (OUT / f"report_{variant}.json").write_text(json.dumps(res, indent=2, default=str))
    print("POOLED", json.dumps(res["pooled"], default=str))
    return res


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "A")
    sys.exit(0)
