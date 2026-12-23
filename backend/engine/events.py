"""Fundamentalna analiza: event study of price reactions to scheduled macro releases (numpy/pandas only).

Every window is fixed in docs/EXPERIMENTS.md (Krug 24) before it was run:
  P0 = last price before t0; minute-k price = close of the bar that ends at t0 + k minutes;
  impulse = extreme of highs/lows in 0-5 min, d = sign(extreme - P0); P30 = minute-30 price;
  Reversal Ratio RR = (extreme - P30)·d / |extreme - P0|;
  pattern A/B (reversal) RR > 1, C (continuation) (P30 - P0)·d >= |extreme - P0|, otherwise partial.
Returns are log returns in percent: r = 100·ln(Pt/Pt-1).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

CAR_MINUTES = (1, 5, 15, 30, 60)
RULES = ("prati_30", "prati_60", "blijedi_30", "blijedi_60")
PRIORITY = ["fomc_sep", "nfp", "cpi", "pce", "ppi", "retail", "gdp", "jolts", "claims"]


@dataclass
class EventResult:
    t0: pd.Timestamp
    kind: str
    car: dict[int, float | None]
    rv_pre: float | None
    rv_post: float | None
    vr: float | None
    direction: int
    impulse_pct: float
    rr: float | None
    pattern: str
    trades: dict[str, float] = field(default_factory=dict)  # gross log return in % per rule

    def as_dict(self) -> dict:
        return {
            "t0": self.t0.isoformat(),
            "kind": self.kind,
            "car": {str(k): (round(v, 4) if v is not None else None) for k, v in self.car.items()},
            "rv_pre": _r(self.rv_pre),
            "rv_post": _r(self.rv_post),
            "vr": _r(self.vr, 2),
            "direction": self.direction,
            "impulse_pct": round(self.impulse_pct, 4),
            "rr": _r(self.rr, 2),
            "pattern": self.pattern,
            "trades": {k: round(v, 4) for k, v in self.trades.items()},
        }


def _r(v: float | None, nd: int = 5) -> float | None:
    return None if v is None or not math.isfinite(v) else round(v, nd)


def group_events(events: dict[str, list[str]]) -> list[tuple[pd.Timestamp, str, list[str]]]:
    """One event per timestamp; the label is the highest-priority release at that minute."""
    by_t: dict[pd.Timestamp, list[str]] = {}
    for kind, times in events.items():
        if kind == "core_cpi":  # same release as CPI
            continue
        for t in times:
            by_t.setdefault(pd.Timestamp(t), []).append(kind)
    out = []
    for t, kinds in sorted(by_t.items()):
        kinds = sorted(set(kinds), key=lambda k: PRIORITY.index(k) if k in PRIORITY else 99)
        out.append((t, kinds[0], kinds))
    return out


def _price_at(close: pd.Series, t: pd.Timestamp, step: pd.Timedelta, tol_bars: int = 2) -> float | None:
    """Close of the bar that ends at `t` (bar index = bar open time); falls back up to tol_bars earlier bars."""
    key = t - step
    i = close.index.searchsorted(key, side="right") - 1
    if i < 0:
        return None
    if key - close.index[i] > step * tol_bars:
        return None
    return float(close.iloc[i])


def analyse_event(df: pd.DataFrame, t0: pd.Timestamp, kind: str, step_min: int) -> EventResult | None:
    """df: OHLC (real prices, not logs) indexed by bar open time (UTC)."""
    step = pd.Timedelta(minutes=step_min)
    lo, hi = t0 - pd.Timedelta(minutes=31) - step, t0 + pd.Timedelta(minutes=61)
    w = df.loc[(df.index >= lo) & (df.index < hi)]
    if len(w) < 10:
        return None
    close = w["close"]
    p0 = _price_at(close, t0, step)
    if p0 is None or p0 <= 0:
        return None
    car: dict[int, float | None] = {}
    for k in CAR_MINUTES:
        if k % step_min:
            car[k] = None
            continue
        pk = _price_at(close, t0 + pd.Timedelta(minutes=k), step, tol_bars=1)
        car[k] = None if pk is None else 100 * math.log(pk / p0)
    first = w.loc[(w.index >= t0) & (w.index < t0 + pd.Timedelta(minutes=5))]
    if first.empty or car.get(30) is None:
        return None
    up, dn = float(first["high"].max()) - p0, p0 - float(first["low"].min())
    d = 1 if up >= dn else -1
    ext = p0 + d * max(up, dn)
    p5 = _price_at(close, t0 + pd.Timedelta(minutes=5), step, tol_bars=1)
    car30 = car[30]
    assert car30 is not None
    p30 = p0 * math.exp(car30 / 100)
    impulse = abs(ext - p0)
    rr = (ext - p30) * d / impulse if impulse > 0 else None
    if rr is not None and rr > 1:
        pattern = "A" if d > 0 else "B"
    elif impulse > 0 and (p30 - p0) * d >= impulse:
        pattern = "C"
    else:
        pattern = "djelomičan"

    def rv(a: pd.Timestamp, b: pd.Timestamp) -> float | None:
        seg = close.loc[(close.index >= a - step) & (close.index < b)]
        if len(seg) < 3:
            return None
        lr = 100 * np.diff(np.log(seg.to_numpy()))
        return float(np.sum(lr**2))

    rv_pre = rv(t0 - pd.Timedelta(minutes=30), t0 - step)
    rv_post = rv(t0, t0 + pd.Timedelta(minutes=30) - step)
    vr = rv_post / rv_pre if rv_pre and rv_post is not None and rv_pre > 0 else None
    trades: dict[str, float] = {}
    if p5 is not None:
        for exit_k in (30, 60):
            pe = _price_at(close, t0 + pd.Timedelta(minutes=exit_k), step, tol_bars=1)
            if pe is None:
                continue
            g = 100 * math.log(pe / p5)
            trades[f"prati_{exit_k}"] = d * g
            trades[f"blijedi_{exit_k}"] = -d * g
    return EventResult(t0, kind, car, rv_pre, rv_post, vr, d, 100 * impulse / p0, rr, pattern, trades)


def t_pvalue(x: np.ndarray) -> float:
    """One-sided p for mean > 0 (normal approximation of the t statistic; fine for n >= 30)."""
    x = np.asarray(x, float)
    if len(x) < 3 or x.std(ddof=1) == 0:
        return 1.0
    t = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(t / math.sqrt(2))


def rule_stats(rets_pct: list[float], cost_pct: float) -> dict:
    net = np.array(rets_pct, float) - cost_pct
    n = len(net)
    if n == 0:
        return {"n": 0}
    h = n // 2
    return {
        "n": n,
        "mean_pct": round(float(net.mean()), 4),
        "win": round(float((net > 0).mean()), 3),
        "first_half": round(float(net[:h].mean()), 4) if h else None,
        "second_half": round(float(net[h:].mean()), 4) if n - h else None,
        "p": round(t_pvalue(net), 4),
    }


def ols_hc3(X: np.ndarray, y: np.ndarray) -> dict:
    """OLS with HC3 heteroskedasticity-robust standard errors."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    n, k = X.shape
    XtX_inv = np.linalg.pinv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    e = y - X @ beta
    h = np.einsum("ij,jk,ik->i", X, XtX_inv, X)
    w = (e / np.clip(1 - h, 1e-8, None)) ** 2
    cov = XtX_inv @ (X.T * w) @ X @ XtX_inv
    se = np.sqrt(np.maximum(np.diag(cov), 0))
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float(e @ e) / ss_tot if ss_tot > 0 else 0.0
    return {
        "beta": beta.tolist(),
        "se": se.tolist(),
        "t": (beta / np.where(se > 0, se, np.nan)).tolist(),
        "r2": r2,
        "n": n,
    }


def proxy_surprises(values: list[tuple[str, float]], min_hist: int = 12) -> dict[str, dict]:
    """Monthly m/m % (log) of an index, PROXY surprise = m/m(M) - m/m(M-1), Z with expanding std (shift 1).

    Returns {"YYYY-MM": {"mm":..., "surprise":..., "z":...}}. FRED values are revised, not first prints.
    """
    s = pd.Series({pd.Timestamp(d): v for d, v in values}).sort_index()
    s = s.asfreq("MS")  # gaps (e.g. a month not published) stay NaN and break the chain honestly
    mm = 100 * np.log(s / s.shift(1))
    sur = mm - mm.shift(1)
    sd = sur.expanding(min_periods=min_hist).std().shift(1)
    out = {}
    for t in sur.index:
        if pd.notna(sur[t]):
            out[t.strftime("%Y-%m")] = {
                "mm": round(float(mm[t]), 4),
                "surprise": round(float(sur[t]), 4),
                "z": round(float(sur[t] / sd[t]), 3) if pd.notna(sd[t]) and sd[t] > 0 else None,
            }
    return out


def reference_month(t0: pd.Timestamp) -> str:
    """Monthly releases (CPI) describe the previous calendar month."""
    first = t0.tz_convert("America/New_York").replace(day=1)
    return (first - pd.Timedelta(days=1)).strftime("%Y-%m")


def surprise_model(rows: list[tuple[float, float]], train_share: float = 0.7) -> dict:
    """rows: chronological (z, car30). Model 1: CAR = a + b·Z, HC3; chronological 70/30 OOS check."""
    if len(rows) < 8:
        return {"ok": False, "n": len(rows), "error": f"premalo događaja ({len(rows)})"}
    z = np.array([r[0] for r in rows])
    y = np.array([r[1] for r in rows])
    full = ols_hc3(np.column_stack([np.ones(len(z)), z]), y)
    cut = max(int(len(z) * train_share), 5)
    tr = ols_hc3(np.column_stack([np.ones(cut), z[:cut]]), y[:cut])
    a, b = tr["beta"]
    pred = a + b * z[cut:]
    yt = y[cut:]
    ss = float(((yt - y[:cut].mean()) ** 2).sum())
    oos_r2 = 1 - float(((yt - pred) ** 2).sum()) / ss if ss > 0 else None
    nz = yt != 0
    acc = float((np.sign(pred[nz]) == np.sign(yt[nz])).mean()) if nz.any() else None
    return {
        "ok": True,
        "n": len(z),
        "n_test": len(yt),
        "beta": round(full["beta"][1], 5),
        "t_hc3": round(full["t"][1], 2) if full["t"][1] == full["t"][1] else None,
        "r2": round(full["r2"], 3),
        "oos_r2": round(oos_r2, 3) if oos_r2 is not None else None,
        "oos_accuracy": round(acc, 3) if acc is not None else None,
    }
