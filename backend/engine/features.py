"""Causal features. Every value at index i uses only bars <= i (verified by the reproducibility test)."""

from __future__ import annotations

import numpy as np

from engine.data import Bars


def sma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        cs = np.cumsum(np.insert(x, 0, 0.0))
        out[n - 1 :] = (cs[n:] - cs[:-n]) / n
    return out


def rolling_std(x: np.ndarray, n: int) -> np.ndarray:
    m = sma(x, n)
    m2 = sma(x * x, n)
    return np.sqrt(np.maximum(m2 - m * m, 0.0))


def atr(b: Bars, n: int = 14) -> np.ndarray:
    prev_c = np.concatenate([[b.c[0]], b.c[:-1]])
    tr = np.maximum(b.h - b.l, np.maximum(np.abs(b.h - prev_c), np.abs(b.l - prev_c)))
    return sma(tr, n)  # simple average (finite memory -> identical live/backtest values)


def rolling_max(x: np.ndarray, n: int) -> np.ndarray:
    """max of x[i-n+1 .. i]"""
    from numpy.lib.stride_tricks import sliding_window_view

    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1 :] = sliding_window_view(x, n).max(axis=1)
    return out


def rolling_min(x: np.ndarray, n: int) -> np.ndarray:
    return -rolling_max(-x, n)


def swings(b: Bars, k: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """Fractal swing highs/lows of strength k. Returns boolean arrays indexed by the *pivot* bar j.

    A pivot at j is only known at bar j + k (confirmation lag) — callers must respect ``confirmed_at = j + k``.
    """
    n = len(b)
    sh = np.zeros(n, bool)
    sl = np.zeros(n, bool)
    if n < 2 * k + 1:
        return sh, sl
    from numpy.lib.stride_tricks import sliding_window_view

    wh = sliding_window_view(b.h, 2 * k + 1)
    wl = sliding_window_view(b.l, 2 * k + 1)
    mid_h = b.h[k : n - k]
    mid_l = b.l[k : n - k]
    left_h = wh[:, :k].max(axis=1)
    right_h = wh[:, k + 1 :].max(axis=1)
    left_l = wl[:, :k].min(axis=1)
    right_l = wl[:, k + 1 :].min(axis=1)
    sh[k : n - k] = (mid_h > left_h) & (mid_h >= right_h)
    sl[k : n - k] = (mid_l < left_l) & (mid_l <= right_l)
    return sh, sl


class SwingBook:
    """Lists of confirmed swing levels available at each bar (for liquidity targets and sweeps)."""

    def __init__(self, b: Bars, k: int = 3) -> None:
        self.k = k
        sh, sl = swings(b, k)
        self.sh_idx = np.flatnonzero(sh)
        self.sl_idx = np.flatnonzero(sl)
        self.sh_px = b.h[self.sh_idx]
        self.sl_px = b.l[self.sl_idx]

    def highs_known_at(self, i: int, lookback: int) -> tuple[np.ndarray, np.ndarray]:
        lo = np.searchsorted(self.sh_idx, i - lookback, side="left")
        hi = np.searchsorted(self.sh_idx, i - self.k, side="right")
        return self.sh_idx[lo:hi], self.sh_px[lo:hi]

    def lows_known_at(self, i: int, lookback: int) -> tuple[np.ndarray, np.ndarray]:
        lo = np.searchsorted(self.sl_idx, i - lookback, side="left")
        hi = np.searchsorted(self.sl_idx, i - self.k, side="right")
        return self.sl_idx[lo:hi], self.sl_px[lo:hi]


def liquidity_target(
    book: SwingBook,
    b: Bars,
    i: int,
    direction: int,
    entry: float,
    risk: float,
    min_rr: float = 2.0,
    lookback: int = 300,
) -> float | None:
    """Nearest *unswept* opposing swing level with reward/risk >= min_rr (None if none exists)."""
    if direction > 0:
        idx, px = book.highs_known_at(i, lookback)
        cands = []
        for j, p in zip(idx, px, strict=True):
            if p - entry >= min_rr * risk and b.h[j + 1 : i + 1].max(initial=-np.inf) < p:
                cands.append(p)
        return min(cands) if cands else None
    idx, px = book.lows_known_at(i, lookback)
    cands = []
    for j, p in zip(idx, px, strict=True):
        if entry - p >= min_rr * risk and b.l[j + 1 : i + 1].min(initial=np.inf) > p:
            cands.append(p)
    return max(cands) if cands else None


def fvgs(b: Bars) -> tuple[np.ndarray, np.ndarray]:
    """3-candle fair value gaps known at the close of bar i (i-2, i-1, i).

    bullish: low[i] > high[i-2]  -> zone [high[i-2], low[i]]
    bearish: high[i] < low[i-2]  -> zone [high[i], low[i-2]]
    """
    n = len(b)
    bull = np.zeros(n, bool)
    bear = np.zeros(n, bool)
    bull[2:] = b.l[2:] > b.h[:-2]
    bear[2:] = b.h[2:] < b.l[:-2]
    return bull, bear


def htf_trend(htf: Bars, n: int = 50) -> np.ndarray:
    """+1 / -1 / 0 bias per HTF bar: close above/below its SMA(n)."""
    m = sma(htf.c, n)
    out = np.zeros(len(htf), np.int8)
    out[htf.c > m] = 1
    out[htf.c < m] = -1
    return out


def session_range(b: Bars, start_h: float, end_h: float, clock: str = "ny") -> tuple[np.ndarray, np.ndarray]:
    """High/low of a session [start_h, end_h) per trading day, available only *after* the session ended.

    Returns arrays aligned to bars: value at i = that day's session range if bar i closes at/after the session end,
    else NaN. ``clock`` = "ny" or "zg" local hours (of bar close time). Sessions crossing midnight are supported
    (e.g. 19 -> 24 NY on the same trading day, since the trading day starts at 17:00 NY).
    """
    hours = b.ny_hour if clock == "ny" else b.zg_hour
    # use bar open hour for membership: open = close - bar length
    bar_h = (b.ct - b.t) / 3600.0
    open_h = (hours - bar_h) % 24
    if start_h < end_h:
        inside = (open_h >= start_h) & (open_h < end_h)
    else:
        inside = (open_h >= start_h) | (open_h < end_h)
    hi = np.full(len(b), np.nan)
    lo = np.full(len(b), np.nan)
    days = b.day
    cur_day = None
    s_hi, s_lo = -np.inf, np.inf
    seen = False
    for i in range(len(b)):
        if days[i] != cur_day:
            cur_day, s_hi, s_lo, seen = days[i], -np.inf, np.inf, False
        if inside[i]:
            s_hi = max(s_hi, b.h[i])
            s_lo = min(s_lo, b.l[i])
            seen = True
        elif seen:  # first bars after the session: the range is complete (conservative: one bar late)
            hi[i], lo[i] = s_hi, s_lo
    return hi, lo


def prev_day_hl(b: Bars) -> tuple[np.ndarray, np.ndarray]:
    """Previous trading day's high/low for every bar (NaN on the first day)."""
    days = b.day
    uniq, first = np.unique(days, return_index=True)
    dh = np.maximum.reduceat(b.h, first)
    dl = np.minimum.reduceat(b.l, first)
    pos = np.searchsorted(uniq, days)
    ph = np.full(len(b), np.nan)
    pl = np.full(len(b), np.nan)
    ok = pos > 0
    ph[ok] = dh[pos[ok] - 1]
    pl[ok] = dl[pos[ok] - 1]
    return ph, pl


def last_opposite_run_open(b: Bars, i: int, direction: int, max_back: int = 20) -> float | None:
    """Open of the first candle in the most recent run of opposite-coloured candles ending at/before i.

    For a bullish CISD (direction=+1) we look for the latest run of bearish candles (close < open); the CISD level is
    the open of the first candle of that run.
    """
    j = i
    stop = max(i - max_back, 0)

    def opp(k: int) -> bool:
        return b.c[k] < b.o[k] if direction > 0 else b.c[k] > b.o[k]

    while j >= stop and not opp(j):
        j -= 1
    if j < stop:
        return None
    while j - 1 >= stop and opp(j - 1):
        j -= 1
    return float(b.o[j])
