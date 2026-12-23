"""Round 117: Freqtrade sample strategies and Grok's 4h Supertrend, rules ported by hand (pre-registered).

The freqtrade-strategies code is read only, never executed. Data: lab/output/aibots116/*_1h.pkl (Binance spot).
PYTHONPATH=. python -m lab.freqtrade117
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.aibots116 import COINS, T0, T1, klines, supertrend
from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "freqtrade117"
FEE = 0.001
ALPHA = 0.05 / 5


def to4h(df: pd.DataFrame) -> pd.DataFrame:
    g = df.resample("4h", origin="epoch")
    out = pd.DataFrame(
        {
            "open": g.open.first(),
            "high": g.high.max(),
            "low": g.low.min(),
            "close": g.close.last(),
            "volume": g.volume.sum(),
        }
    )
    return out.dropna()


def ema(s: pd.Series, n: int) -> pd.Series:
    e = s.ewm(span=n, adjust=False).mean()
    e.iloc[: n - 1] = np.nan
    return e


def tema(s: pd.Series, n: int) -> pd.Series:
    e1 = s.ewm(span=n, adjust=False).mean()
    e2 = e1.ewm(span=n, adjust=False).mean()
    e3 = e2.ewm(span=n, adjust=False).mean()
    t = 3 * e1 - 3 * e2 + e3
    t.iloc[: 3 * (n - 1)] = np.nan
    return t


def st_dir(df: pd.DataFrame, m: float, p: int) -> np.ndarray:
    """Standard Supertrend direction (Wilder ATR, final bands): +1 up, -1 down, 0 unknown."""
    h, lo, c = df["high"].to_numpy(), df["low"].to_numpy(), df["close"].to_numpy()
    pc = np.concatenate([[np.nan], c[:-1]])
    tr = np.nanmax(np.vstack([h - lo, np.abs(h - pc), np.abs(lo - pc)]), axis=0)
    atr = pd.Series(tr).ewm(alpha=1 / p, adjust=False, min_periods=p).mean().to_numpy()
    hl2 = (h + lo) / 2
    bu, bl = hl2 + m * atr, hl2 - m * atr
    n = len(c)
    fu, fl, d = np.full(n, np.nan), np.full(n, np.nan), np.zeros(n, dtype=int)
    for i in range(n):
        if np.isnan(atr[i]):
            continue
        if i == 0 or np.isnan(fu[i - 1]):
            fu[i], fl[i], d[i] = bu[i], bl[i], 1 if c[i] > bu[i] else -1
            continue
        fu[i] = bu[i] if (bu[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = bl[i] if (bl[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        if d[i - 1] == 1:
            d[i] = -1 if c[i] < fl[i] else 1
        else:
            d[i] = 1 if c[i] > fu[i] else -1
    return d


def ft_backtest(
    df: pd.DataFrame,
    enter: np.ndarray,
    exit_: np.ndarray,
    roi: dict[int, float],
    stop: float,
    trail: tuple[float, float] | None = None,
) -> pd.DataFrame:
    o, h, lo, t = df["open"].to_numpy(), df["high"].to_numpy(), df["low"].to_numpy(), df.index
    keys = sorted(roi)
    out, i, n = [], 1, len(df)
    while i < n:
        if not enter[i - 1]:
            i += 1
            continue
        e, te, j = o[i], t[i], i
        top, px = e, None
        while j < n:
            sl = top * (1 + stop) if trail else e * (1 + stop)
            if trail and top / e - 1 > trail[1]:
                sl = max(sl, top * (1 - trail[0]))
            if lo[j] <= sl:
                px = min(o[j], sl)
                break
            mins = (t[j] - te).total_seconds() / 60
            r = roi[max(k for k in keys if k <= mins)]
            target = e * (1 + r)
            if h[j] >= target:
                px = max(o[j], target)
                break
            top = max(top, h[j])
            if exit_[j] and j + 1 < n:
                j += 1
                px = o[j]
                break
            j += 1
        if px is None:
            break
        out.append({"t": te, "i": i, "bars": j - i, "net": px / e - 1 - 2 * FEE})
        i = j + 1
    return pd.DataFrame(out)


def f1_multima(df: pd.DataFrame) -> pd.DataFrame:
    c = df["close"]
    tm = {k: tema(c, k) for k in {15, 30, 45} | {68 * k for k in range(1, 12)}}
    enter = ((tm[30] < tm[15]) & (tm[45] < tm[30])).to_numpy()
    ex = np.zeros(len(df), dtype=bool)
    for k in range(2, 12):
        ex |= (tm[68 * k] > tm[68 * (k - 1)]).to_numpy()
    return ft_backtest(df, enter, ex, {0: 0.523, 1553: 0.123, 2332: 0.076, 3169: 0.0}, -0.345)


def cross_above(a: pd.Series, b: pd.Series) -> np.ndarray:
    return ((a > b) & (a.shift(1) <= b.shift(1))).to_numpy()


def f2_average(df: pd.DataFrame) -> pd.DataFrame:
    s, m = ema(df["close"], 8), ema(df["close"], 21)
    return ft_backtest(df, cross_above(s, m) & (df.volume > 0).to_numpy(), cross_above(m, s), {0: 0.5}, -0.2)


def f3_reinforced(df: pd.DataFrame) -> pd.DataFrame:
    s, m = ema(df["close"], 8), ema(df["close"], 21)
    big = df["close"].resample("48h", origin="epoch").last()
    sma = big.rolling(50).mean()
    # value of the last *completed* 48h candle, known at its close
    sma_known = sma.shift(1, freq="48h").reindex(df.index, method="ffill")
    enter = cross_above(s, m) & (df["close"] > sma_known).to_numpy()
    return ft_backtest(df, enter, cross_above(m, s), {0: 0.5}, -0.2)


def f4_supertrend(df: pd.DataFrame) -> pd.DataFrame:
    up = [st_dir(df, m, p) == 1 for m, p in ((4, 8), (7, 9), (1, 8))]
    dn = [st_dir(df, m, p) == -1 for m, p in ((1, 16), (3, 18), (6, 18))]
    enter, ex = up[0] & up[1] & up[2], dn[0] & dn[1] & dn[2]
    enter[:199] = False
    roi = {0: 0.087, 372: 0.058, 861: 0.029, 2221: 0.0}
    return ft_backtest(df, enter, ex, roi, -0.265, trail=(0.05, 0.144))


def g5_grok4h(df: pd.DataFrame) -> pd.DataFrame:
    st, d = supertrend(df)
    e200 = df["close"].ewm(span=200, adjust=False).mean().to_numpy()
    c, t = df["close"].to_numpy(), df.index
    out, pos, entry, ei = [], False, 0.0, 0
    for i in range(211, len(c)):
        if pos and d[i] == -1:
            out.append({"t": t[ei], "i": ei, "bars": i - ei, "net": c[i] / entry - 1 - 2 * FEE})
            pos = False
        if not pos and d[i - 1] == -1 and d[i] == 1 and c[i] > e200[i]:
            pos, entry, ei = True, c[i], i
    return pd.DataFrame(out)


def control(dfs: dict[str, pd.DataFrame], trs: pd.DataFrame, rng: np.random.Generator) -> np.ndarray:
    pools = []
    for coin, g in trs.groupby("coin"):
        c = dfs[coin]["close"].to_numpy()
        ok = np.where((dfs[coin].index >= T0) & (dfs[coin].index < T1))[0]
        pools.append((c, ok, g.bars.to_numpy()))
    res = np.empty(200)
    for k in range(200):
        tot, cnt = 0.0, 0
        for c, ok, bars in pools:
            e = ok[rng.integers(len(ok), size=len(bars))]
            x = np.minimum(e + np.maximum(bars, 1), len(c) - 1)
            tot += float((c[x] / c[e] - 1 - 2 * FEE).sum())
            cnt += len(bars)
        res[k] = tot / cnt
    return res


def evaluate(tr: pd.DataFrame, dfs: dict[str, pd.DataFrame], rng: np.random.Generator) -> dict[str, Any]:
    tr = tr[(tr.t >= T0) & (tr.t < T1)].sort_values("t").reset_index(drop=True)
    st = stats(tr.net.to_numpy())
    h = len(tr) // 2
    yrs = tr.groupby(tr.t.dt.year).net.mean()
    coins = tr.groupby("coin").net.mean()
    ctrl = control(dfs, tr, rng)
    res = {
        **{k: v for k, v in st.items()},
        "mean_pct": float(tr.net.mean() * 100),
        "halves_pct": [float(tr.net.iloc[:h].mean() * 100), float(tr.net.iloc[h:].mean() * 100)],
        "coins_pct": {k: round(float(v) * 100, 3) for k, v in coins.items()},
        "years_pct": {int(k): round(float(v) * 100, 3) for k, v in yrs.items()},
        "control_mean_pct": float(ctrl.mean() * 100),
        "control_p95_pct": float(np.percentile(ctrl, 95) * 100),
        "compound_equal_alloc_pct": float(((1 + tr.net / 4).prod() - 1) * 100),
    }
    res["passed"] = bool(
        st["n"] >= 100
        and st["mean_r"] > 0
        and st["p"] < ALPHA
        and min(res["halves_pct"]) > 0
        and (coins > 0).sum() >= 3
        and (yrs > 0).sum() >= 4
        and (st["without_top5"] or -1) > 0
        and st["mean_r"] > np.percentile(ctrl, 95)
    )
    return res


def run() -> dict[str, Any]:
    rng = np.random.default_rng(117)
    h1 = {c: klines(c, "1h") for c in COINS}
    h4 = {c: to4h(d) for c, d in h1.items()}
    specs = {
        "F1_MultiMa_4h": (f1_multima, h4),
        "F2_AverageStrategy_4h": (f2_average, h4),
        "F3_ReinforcedAverage_4h": (f3_reinforced, h4),
        "F4_Supertrend_1h": (f4_supertrend, h1),
        "G5_Grok_Supertrend_4h_long": (g5_grok4h, h4),
    }
    res: dict[str, Any] = {"round": 117}
    for name, (fn, dfs) in specs.items():
        tr = pd.concat([fn(d).assign(coin=c) for c, d in dfs.items()])
        res[name] = evaluate(tr, dfs, rng)
        print(name, {k: res[name][k] for k in ("n", "mean_pct", "p", "win", "pf", "passed")}, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
