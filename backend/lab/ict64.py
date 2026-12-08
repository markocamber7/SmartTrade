"""Round 64: ICT Silver Bullet, CBDR standard deviations and the "Tuesday low" claim (newsqlguru/ict-index transcripts).

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.ict64
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "ict64"
NY = "America/New_York"
YEARS = [2022, 2023, 2024, 2025]
HD = {"US100": "NSXUSD", "US500": "SPXUSD", "EURUSD": "EURUSD", "GBPUSD": "GBPUSD", "XAUUSD": "XAUUSD"}
FRAME = {"US100": 10.0, "US500": 10.0, "EURUSD": 0.0015, "GBPUSD": 0.0015, "XAUUSD": 3.0}
# (name, start minute, end minute, exit minute) in New York minutes since midnight
WINDOWS = (("london", 180, 240, 570), ("am", 600, 660, 955), ("pm", 840, 900, 955))


def _ny(m1: pd.DataFrame) -> pd.DataFrame:
    loc = m1.copy()
    loc.index = loc.index.tz_convert(NY)
    return loc


def _sim(side: int, entry: float, stop: float, target: float, h: np.ndarray, lo: np.ndarray, c: np.ndarray) -> float:
    """Price at exit; bars start with the fill bar, stop checked before target in the same bar."""
    for k in range(len(h)):
        if (lo[k] <= stop) if side > 0 else (h[k] >= stop):
            return stop
        if (h[k] >= target) if side > 0 else (lo[k] <= target):
            return target
    return float(c[-1])


def _trade(side, entry, stop, target, h, lo, c, cost) -> tuple[float, float]:
    risk = (entry - stop) * side
    px = _sim(side, entry, stop, target, h, lo, c)
    gross = (px - entry) * side
    return (gross - cost) / risk, gross / risk


def silver_bullet(inst: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> list[dict[str, Any]]:
    loc = _ny(m1)
    rows: list[dict[str, Any]] = []
    prev: tuple[float, float] | None = None
    for day, d in loc.groupby(loc.index.date):
        o, h, lo, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
        tm = (d.index.hour * 60 + d.index.minute).to_numpy()
        if prev is not None and len(d) > 300:
            for name, s, e, ex in WINDOWS:
                pre = tm < s
                if not pre.any():
                    continue
                hi0, lo0 = h[pre].max(), lo[pre].min()
                idx = np.where((tm >= s) & (tm < e))[0]
                idx = idx[idx >= 2]
                sig = None
                for i in idx:
                    if lo[i] > h[i - 2]:
                        sig = (i, 1, lo[i], lo[i - 2])
                        break
                    if h[i] < lo[i - 2]:
                        sig = (i, -1, h[i], h[i - 2])
                        break
                if sig is None:
                    continue
                i, side, entry, stop = sig
                levels = [prev[0], hi0] if side > 0 else [prev[1], lo0]
                beyond = [x for x in levels if (x - entry) * side > 0]
                if not beyond:
                    continue
                target = min(beyond) if side > 0 else max(beyond)
                if (target - entry) * side < FRAME[inst] or (entry - stop) * side <= 0:
                    continue
                touch = (lo <= entry) if side > 0 else (h >= entry)
                j = next((k for k in range(i + 1, len(d)) if tm[k] < e and touch[k]), None)
                if j is None:
                    continue
                fill = min(o[j], entry) if side > 0 else max(o[j], entry)
                end = np.searchsorted(tm, ex)
                if end <= j:
                    continue
                sl = slice(j, end)
                r, g = _trade(side, fill, stop, target, h[sl], lo[sl], c[sl], cost)
                rs = 1 if rng.random() < 0.5 else -1
                rr, rg = _trade(
                    rs, fill, fill - rs * abs(fill - stop), fill + rs * abs(target - fill), h[sl], lo[sl], c[sl], cost
                )
                base = {"day": pd.Timestamp(day), "inst": inst, "window": name}
                rows.append(base | {"control": False, "side": side, "r": r, "gross_r": g})
                rows.append(base | {"control": True, "side": rs, "r": rr, "gross_r": rg})
        if len(d):
            prev = (float(h.max()), float(lo.min()))
    return rows


def cbdr(inst: str, m1: pd.DataFrame, cost: float, rng: np.random.Generator) -> list[dict[str, Any]]:
    loc = _ny(m1)
    days = list(loc.groupby(loc.index.date))
    closes = pd.Series({pd.Timestamp(k): g["close"].iloc[-1] for k, g in days})
    sma = closes.rolling(20).mean()
    rows: list[dict[str, Any]] = []
    for n in range(1, len(days)):
        (pday, pd_), (day, d) = days[n - 1], days[n]
        win = pd_.between_time("14:00", "19:59")
        if len(win) < 300:
            continue
        m5 = win.resample("5min").agg({"open": "first", "close": "last"}).dropna()
        top, bot = float(m5.max(axis=1).max()), float(m5.min(axis=1).min())
        rng_ = top - bot
        if rng_ <= 0 or rng_ > 0.0040:
            continue
        bias = 0
        ps = sma.get(pd.Timestamp(pday))
        if ps is not None and not np.isnan(ps):
            bias = 1 if closes[pd.Timestamp(pday)] > ps else -1
        o, h, lo, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
        tm = (d.index.hour * 60 + d.index.minute).to_numpy()
        buy, sell, mid = bot - 2 * rng_, top + 2 * rng_, (top + bot) / 2
        end = np.searchsorted(tm, 720)
        hit = None
        for k in np.where(tm < 300)[0]:
            b, s_ = lo[k] <= buy, h[k] >= sell
            if b and s_:
                break
            if b or s_:
                hit = (k, 1 if b else -1)
                break
        if hit is None or end <= hit[0]:
            continue
        k, side = hit
        entry = buy if side > 0 else sell
        fill = min(o[k], entry) if side > 0 else max(o[k], entry)
        stop = entry - side * 2 * rng_
        sl = slice(k, end)
        r, g = _trade(side, fill, stop, mid, h[sl], lo[sl], c[sl], cost)
        rs = 1 if rng.random() < 0.5 else -1
        rr, rg = _trade(rs, fill, fill - rs * abs(fill - stop), fill + rs * abs(mid - fill), h[sl], lo[sl], c[sl], cost)
        base = {"day": pd.Timestamp(day), "inst": inst, "with_bias": side == bias}
        rows.append(base | {"control": False, "side": side, "r": r, "gross_r": g})
        rows.append(base | {"control": True, "side": rs, "r": rr, "gross_r": rg})
    return rows


def weekly_low(m1s: dict[str, pd.DataFrame], rng: np.random.Generator, perms: int = 10000) -> dict[str, Any]:
    def stat(o, h, lo, c, wd):
        """Share of up weeks whose low is on Mon/Tue, and on Tue; weeks = consecutive runs of Mon..Fri."""
        mt = tu = up = 0
        start = 0
        for k in range(1, len(wd) + 1):
            if k == len(wd) or wd[k] <= wd[k - 1]:
                if k - start >= 4 and c[k - 1] > o[start]:
                    up += 1
                    a = start + int(np.argmin(lo[start:k]))
                    mt += wd[a] <= 1
                    tu += wd[a] == 1
                start = k
        return mt, tu, up

    res: dict[str, Any] = {}
    tot = np.zeros(3)
    null_mt = np.zeros(perms)
    for inst, m1 in m1s.items():
        loc = _ny(m1)
        dd = loc.resample("1D").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        dd = dd[dd.index.dayofweek < 5]
        o, h, lo, c = (dd[k].to_numpy() for k in ("open", "high", "low", "close"))
        wd = dd.index.dayofweek.to_numpy()
        mt, tu, up = stat(o, h, lo, c, wd)
        res[inst] = {"up_weeks": up, "low_mon_or_tue": mt / up, "low_tue": tu / up}
        tot += (mt, tu, up)
        # null: same daily bars (relative to open), random order, chained open = previous close
        rel = np.stack([h / o, lo / o, c / o], axis=1)
        for p in range(perms):
            perm = rel[rng.permutation(len(rel))]
            cc = np.cumprod(perm[:, 2])
            oo = np.concatenate([[1.0], cc[:-1]])
            m, _, u = stat(oo, perm[:, 0] * oo, perm[:, 1] * oo, cc, wd)
            null_mt[p] += m
        res[inst]["n_days"] = len(dd)
    share = tot[0] / tot[2]
    null_share = null_mt / tot[2]
    res["pooled"] = {
        "up_weeks": int(tot[2]),
        "low_mon_or_tue": float(share),
        "low_tue": float(tot[1] / tot[2]),
        "null_mean_mon_or_tue": float(null_share.mean()),
        "p_vs_null": float((null_share >= share).mean()),
        "passes": bool(share >= 0.70 and (null_share >= share).mean() < 0.05),
    }
    return res


def _evaluate(df: pd.DataFrame, alpha: float) -> dict[str, Any]:
    real, ctrl = df[~df.control], df[df.control]
    y = real.day.dt.year
    tr, va, te = (stats(real[m].r.to_numpy()) for m in (y <= 2023, y == 2024, y == 2025))
    ok = bool(
        tr.get("mean_r", -1) > 0
        and va.get("mean_r", -1) > 0
        and te.get("n", 0) >= 100
        and te["mean_r"] > 0
        and te["p"] < alpha
        and (te["without_top5"] or -1) > 0
    )
    return {
        "train": tr,
        "validation_2024": va,
        "test_2025": te,
        "gross_mean_r_all": float(real.gross_r.mean()) if len(real) else None,
        "random_side_control": stats(ctrl.r.to_numpy()),
        "random_side_gross_mean_r": float(ctrl.gross_r.mean()) if len(ctrl) else None,
        "passes": ok,
    }


def run() -> dict[str, Any]:
    from engine.costs import COSTS
    from engine.data import load_m1

    rng = np.random.default_rng(64)
    m1s = {k: load_m1(v, YEARS) for k, v in HD.items()}
    sb = pd.DataFrame([r for k, m in m1s.items() for r in silver_bullet(k, m, COSTS[k].round_trip, rng)])
    cb = pd.DataFrame([r for k in ("EURUSD", "GBPUSD") for r in cbdr(k, m1s[k], COSTS[k].round_trip, rng)])
    res: dict[str, Any] = {"round": 64, "alpha": 0.025}
    res["A_silver_bullet"] = _evaluate(sb, 0.025) | {
        "by_inst_all": {k: stats(g.r.to_numpy()) for k, g in sb[~sb.control].groupby("inst")},
        "by_window_all": {k: stats(g.r.to_numpy()) for k, g in sb[~sb.control].groupby("window")},
    }
    y = cb.day.dt.year
    tr_b1 = stats(cb[(~cb.control) & (y <= 2023)].r.to_numpy())
    tr_b2 = stats(cb[(~cb.control) & (y <= 2023) & cb.with_bias].r.to_numpy())
    pick = "B2" if tr_b2.get("mean_r", -9) > tr_b1.get("mean_r", -9) else "B1"
    cbp = cb[cb.with_bias] if pick == "B2" else cb
    res["B_cbdr"] = {"train_B1": tr_b1, "train_B2": tr_b2, "pick": pick} | _evaluate(cbp, 0.025)
    res["C_tuesday_low"] = weekly_low(m1s, rng)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    pd.concat([sb.assign(model="A"), cb.assign(model="B")]).to_pickle(OUT / "trades.pkl")
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
