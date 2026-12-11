"""Round 105: Supertrend(10,3) and Ichimoku(9,26,52) long-only on the survivorship-free crypto universe (round 51).

PYTHONPATH=. python -m lab.yt105
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.survivor51 import universe

OUT = Path(__file__).resolve().parent / "output" / "yt105"
DATA = Path(__file__).resolve().parent / "output" / "survivor51" / "d"
COST = 0.0018
ALPHA = 0.025
START, END = pd.Timestamp("2018-01-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")


def supertrend_dir(d: pd.DataFrame, n: int = 10, mult: float = 3.0) -> np.ndarray:
    h, lo, c = d["high"].to_numpy(), d["low"].to_numpy(), d["close"].to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    tr = np.nanmax(np.c_[h - lo, np.abs(h - pc), np.abs(lo - pc)], axis=1)
    atr = pd.Series(tr).ewm(alpha=1 / n, adjust=False, min_periods=n).mean().to_numpy()
    mid = (h + lo) / 2
    ub, lb = mid + mult * atr, mid - mult * atr
    fub, flb = ub.copy(), lb.copy()
    dirn = np.zeros(len(c), int)
    for i in range(1, len(c)):
        if np.isnan(atr[i]):
            continue
        fub[i] = ub[i] if (np.isnan(fub[i - 1]) or ub[i] < fub[i - 1] or c[i - 1] > fub[i - 1]) else fub[i - 1]
        flb[i] = lb[i] if (np.isnan(flb[i - 1]) or lb[i] > flb[i - 1] or c[i - 1] < flb[i - 1]) else flb[i - 1]
        prev = dirn[i - 1] or 1
        if prev > 0:
            dirn[i] = -1 if c[i] < flb[i] else 1
        else:
            dirn[i] = 1 if c[i] > fub[i] else -1
    return dirn


def st_signals(d: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    dirn = supertrend_dir(d)
    prev = np.r_[0, dirn[:-1]]
    return (dirn == 1) & (prev == -1), dirn == -1


def ichimoku_signals(d: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    h, lo, c = d["high"], d["low"], d["close"]
    tenkan = (h.rolling(9).max() + lo.rolling(9).min()) / 2
    kijun = (h.rolling(26).max() + lo.rolling(26).min()) / 2
    span_a = ((tenkan + kijun) / 2).shift(26)
    span_b = ((h.rolling(52).max() + lo.rolling(52).min()) / 2).shift(26)
    cond = ((c > np.maximum(span_a, span_b)) & (tenkan > kijun)).to_numpy()
    prev = np.r_[False, cond[:-1]]
    return cond & ~prev, (c < kijun).to_numpy()


def trades(c: np.ndarray, entry: np.ndarray, exit_: np.ndarray, delisted: bool) -> list[tuple[int, int, float]]:
    out, i, n = [], 0, len(c)
    while i < n - 1:
        if not entry[i]:
            i += 1
            continue
        j = i + 1
        while j < n and not exit_[j]:
            j += 1
        if j >= n:
            if not delisted:
                break
            j = n - 1
        out.append((i, j, c[j] / c[i] - 1 - COST))
        i = j + 1
    return out


def run() -> dict[str, Any]:
    data = {f.stem: pd.read_pickle(f) for f in sorted(DATA.glob("*.pkl"))}
    data = {k: v for k, v in data.items() if len(v)}
    uni = universe(data)
    rng = np.random.default_rng(105)
    res: dict[str, Any] = {"round": 105}
    for name, fn in (("S1_supertrend", st_signals), ("S2_ichimoku", ichimoku_signals)):
        rows, pools = [], []
        for s, full in data.items():
            delisted_all = full.index[-1] < END - pd.Timedelta(days=5)
            gap = full.index.to_series().diff() > pd.Timedelta(days=3)
            segs = list(full.groupby(gap.cumsum()))
            for k, (_, d) in enumerate(segs):
                if len(d) < 120:
                    continue
                c = d["close"].to_numpy()
                inu = uni[s].reindex(d.index).fillna(False).to_numpy() if s in uni else np.zeros(len(d), bool)
                okt = (d.index >= START) & (d.index < END)
                en, ex = fn(d)
                tr = [x for x in trades(c, en, ex, delisted_all and k == len(segs) - 1) if inu[x[0]] and okt[x[0]]]
                for i, j, r in tr:
                    rows.append({"t": d.index[i], "sym": s, "days": j - i, "net": r})
                cand = np.where(inu & okt)[0]
                cand = cand[cand < len(c) - 2]
                if tr and len(cand):
                    pools.append((c, cand, np.array([j - i for i, j, _ in tr])))
        t = pd.DataFrame(rows).sort_values("t").reset_index(drop=True)
        st = stats(t.net.to_numpy())
        h = len(t) // 2
        halves = [float(t.net.iloc[:h].mean()), float(t.net.iloc[h:].mean())]
        ctrl = np.empty(200)
        for m in range(200):
            tot = cnt = 0
            for c, cand, hold in pools:
                e = cand[rng.integers(len(cand), size=len(hold))]
                x = np.minimum(e + hold, len(c) - 1)
                tot += float((c[x] / c[e] - 1 - COST).sum())
                cnt += len(hold)
            ctrl[m] = tot / cnt
        p95 = float(np.percentile(ctrl, 95))
        yrs = t.groupby(t.t.dt.year).net.mean()
        ok = bool(
            st["n"] >= 300
            and st["mean_r"] > 0
            and st["p"] < ALPHA
            and min(halves) > 0
            and (yrs > 0).sum() >= 6
            and (st["without_top5"] or -1) > 0
            and st["mean_r"] > p95
        )
        res[name] = {
            **st,
            "halves": halves,
            "coins": int(t.sym.nunique()),
            "avg_days": float(t.days.mean()),
            "years": {int(y): round(v * 100, 2) for y, v in yrs.items()},
            "control_mean": float(ctrl.mean()),
            "control_p95": p95,
            "median": float(t.net.median()),
            "pass": ok,
        }
        t.to_csv(OUT / f"{name}.csv") if OUT.exists() else None
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
