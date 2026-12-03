"""Isplativost parova: whether a pair of instruments is worth trading as a spread (statistical arbitrage).

Four standard tests on daily log prices, then an out-of-sample trading check with costs:
  1. correlation (of daily log returns; level correlation is shown too but is misleading for trending prices)
  2. Engle-Granger cointegration: OLS hedge ratio y = a + b*x, ADF on the residual spread (EG critical values)
  3. half-life of mean reversion: dS_t = alpha + beta*S_{t-1} + e  ->  t_1/2 = -ln 2 / beta
  4. Augmented Dickey-Fuller on the spread (lag order chosen by AIC)
  5. chronological 70/30: every parameter (hedge ratio, mean, std, half-life) fitted on the first 70 %, the z-score
     rule is traded only on the last 30 %, with costs on both legs.

numpy only. p-values are reported as bands from the published MacKinnon (2010) asymptotic critical values instead of
an invented exact p. The verdict thresholds are pre-registered in docs/EXPERIMENTS.md (Isplativost parova).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

# MacKinnon (2010) asymptotic critical values, constant, no trend
ADF_CV = {"1%": -3.43, "5%": -2.86, "10%": -2.57}  # one series (ADF)
EG_CV = {"1%": -3.90, "5%": -3.34, "10%": -3.04}  # residual of a 2-variable cointegrating regression

# pre-registered rule (docs/EXPERIMENTS.md, "Isplativost parova")
ENTRY_Z = 2.0
EXIT_Z = 0.0
STOP_Z = 4.0
TRAIN_SHARE = 0.7
MIN_OBS = 250
HL_MIN, HL_MAX = 1.0, 60.0
MIN_OOS_TRADES = 5


def _ols(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Coefficients, classical standard errors and residual sum of squares."""
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    n, k = X.shape
    rss = float(resid @ resid)
    s2 = rss / max(n - k, 1)
    cov = s2 * np.linalg.pinv(X.T @ X)
    return beta, np.sqrt(np.maximum(np.diag(cov), 0.0)), rss


def adf(y: np.ndarray, max_lag: int | None = None) -> dict:
    """ADF with constant: dy_t = a + b*y_{t-1} + sum g_i dy_{t-i} + e. Lag order by AIC (0..max_lag)."""
    y = np.asarray(y, float)
    n = len(y)
    if max_lag is None:
        max_lag = int(12 * (n / 100) ** 0.25)
    max_lag = max(0, min(max_lag, n // 4))
    dy = np.diff(y)
    best = None
    for p in range(max_lag + 1):
        # common sample so AIC values are comparable across p
        t0 = max_lag
        Y = dy[t0:]
        cols = [np.ones(len(Y)), y[t0:-1]]
        cols += [dy[t0 - i : len(dy) - i] for i in range(1, p + 1)]
        X = np.column_stack(cols)
        beta, se, rss = _ols(X, Y)
        aic = len(Y) * math.log(rss / len(Y)) + 2 * X.shape[1]
        if best is None or aic < best[0]:
            best = (aic, p, beta[1], se[1], len(Y))
    assert best is not None
    _, p, b, se, nobs = best
    return {"stat": float(b / se) if se > 0 else 0.0, "lags": p, "nobs": nobs, "beta": float(b)}


def p_band(stat: float, cv: dict[str, float]) -> str:
    for level in ("1%", "5%", "10%"):
        if stat < cv[level]:
            return f"< {level[:-1]} %"
    return "> 10 %"


def half_life(spread: np.ndarray) -> float | None:
    s = np.asarray(spread, float)
    ds = np.diff(s)
    X = np.column_stack([np.ones(len(ds)), s[:-1]])
    beta, _, _ = _ols(X, ds)
    b = float(beta[1])
    if b >= 0:
        return None  # no mean reversion: half-life infinite
    return -math.log(2) / b


def hedge(y: np.ndarray, x: np.ndarray) -> tuple[float, float]:
    X = np.column_stack([np.ones(len(x)), x])
    beta, _, _ = _ols(X, y)
    return float(beta[0]), float(beta[1])


@dataclass
class Trade:
    entry_i: int
    exit_i: int
    side: int  # +1 long spread (long y, short b*x), -1 short spread
    ret: float  # log return on gross exposure (|1| + |b|), after costs
    reason: str


def backtest(
    y: np.ndarray,
    x: np.ndarray,
    a: float,
    b: float,
    mu: float,
    sd: float,
    cost_y: float,
    cost_x: float,
    max_hold: int,
) -> list[Trade]:
    """z-score rule on a fixed (train-fitted) spread; decisions at close t, filled at close t (daily data).

    Return per trade = side * (dS) / (1 + |b|) minus round-trip costs of both legs weighted the same way,
    where costs are fractional (e.g. 0.0002 = 2 bp round trip). All prices are logs.
    """
    s = y - a - b * x
    z = (s - mu) / sd
    gross = 1.0 + abs(b)
    rt_cost = (cost_y + abs(b) * cost_x) / gross
    trades: list[Trade] = []
    pos, i0 = 0, -1
    for t in range(len(z)):
        if pos == 0:
            if z[t] >= ENTRY_Z and z[t] < STOP_Z:
                pos, i0 = -1, t
            elif z[t] <= -ENTRY_Z and z[t] > -STOP_Z:
                pos, i0 = 1, t
            continue
        reason = ""
        if (pos == -1 and z[t] <= EXIT_Z) or (pos == 1 and z[t] >= EXIT_Z):
            reason = "povrat na sredinu"
        elif abs(z[t]) >= STOP_Z:
            reason = "stop |z| ≥ 4"
        elif t - i0 >= max_hold:
            reason = "vremenski stop"
        elif t == len(z) - 1:
            reason = "kraj podataka"
        if reason:
            r = pos * (s[t] - s[i0]) / gross - rt_cost
            trades.append(Trade(i0, t, pos, float(r), reason))
            pos = 0
    return trades


def trade_stats(trades: list[Trade]) -> dict:
    if not trades:
        return {
            "n": 0,
            "total_pct": 0.0,
            "mean_pct": None,
            "win": None,
            "pf": None,
            "hold_days": None,
            "max_dd_pct": 0.0,
            "p": 1.0,
        }
    r = np.array([t.ret for t in trades])
    eq = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:] - eq)) if len(eq) else 0.0
    gains, losses = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": len(trades),
        "total_pct": round(float((math.exp(eq[-1]) - 1) * 100), 2),
        "mean_pct": round(float(r.mean() * 100), 3),
        "win": round(float((r > 0).mean()), 3),
        "pf": round(float(gains / losses), 2) if losses > 0 else None,
        "hold_days": round(float(np.mean([t.exit_i - t.entry_i for t in trades])), 1),
        "max_dd_pct": round(dd * 100, 2),
        "p": _p_mean_positive(r),
    }


def _p_mean_positive(r: np.ndarray) -> float:
    """One-sided p for mean > 0 (t statistic, normal approximation)."""
    if len(r) < 3 or r.std(ddof=1) == 0:
        return 1.0
    t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))
    return round(0.5 * math.erfc(t / math.sqrt(2)), 4)


def analyse(
    ly: np.ndarray, lx: np.ndarray, cost_y: float = 0.0002, cost_x: float = 0.0002, periods_per_year: int = 252
) -> dict:
    """Full report for log-price arrays already aligned on the same dates."""
    ly, lx = np.asarray(ly, float), np.asarray(lx, float)
    n = len(ly)
    if n < MIN_OBS:
        return {"ok": False, "error": f"premalo zajedničkih dana ({n} < {MIN_OBS})", "n_obs": n}
    ry, rx = np.diff(ly), np.diff(lx)
    corr_ret = float(np.corrcoef(ry, rx)[0, 1])
    corr_lvl = float(np.corrcoef(ly, lx)[0, 1])
    cut = int(n * TRAIN_SHARE)

    # full-sample tests (descriptive)
    a_f, b_f = hedge(ly, lx)
    s_full = ly - a_f - b_f * lx
    eg_full = adf(s_full)
    hl_full = half_life(s_full)

    # train-only fit -> used for the verdict and the OOS trading check
    a, b = hedge(ly[:cut], lx[:cut])
    s_tr = ly[:cut] - a - b * lx[:cut]
    eg_tr = adf(s_tr)
    hl_tr = half_life(s_tr)
    mu, sd = float(s_tr.mean()), float(s_tr.std(ddof=1))
    max_hold = int(min(max(3 * (hl_tr or HL_MAX), 5), 3 * HL_MAX))
    tr_trades = backtest(ly[:cut], lx[:cut], a, b, mu, sd, cost_y, cost_x, max_hold)
    oos_trades = backtest(ly[cut:], lx[cut:], a, b, mu, sd, cost_y, cost_x, max_hold)
    s_oos = ly[cut:] - a - b * lx[cut:]
    eg_oos = adf(s_oos)

    tests = {
        "correlation": {"returns": round(corr_ret, 3), "levels": round(corr_lvl, 3)},
        "cointegration": {
            "stat": round(eg_tr["stat"], 2),
            "p": p_band(eg_tr["stat"], EG_CV),
            "cv": EG_CV,
            "hedge_ratio": round(b, 4),
            "full_stat": round(eg_full["stat"], 2),
            "full_p": p_band(eg_full["stat"], EG_CV),
            "oos_stat": round(eg_oos["stat"], 2),
            "oos_p": p_band(eg_oos["stat"], EG_CV),
        },
        "half_life": {
            "train_days": round(hl_tr, 1) if hl_tr else None,
            "full_days": round(hl_full, 1) if hl_full else None,
        },
        "adf": {
            "stat": round(eg_tr["stat"], 2),
            "p": p_band(eg_tr["stat"], ADF_CV),
            "lags": eg_tr["lags"],
            "nobs": eg_tr["nobs"],
            "cv": ADF_CV,
        },
    }
    oos = trade_stats(oos_trades)
    reasons: list[str] = []
    coint_ok = eg_tr["stat"] < EG_CV["5%"]
    hl_ok = hl_tr is not None and HL_MIN <= hl_tr <= HL_MAX
    if not coint_ok:
        reasons.append("spread nije kointegriran na treningu (Engle-Granger p > 5 %)")
    if not hl_ok:
        reasons.append(
            "nema povrata na sredinu"
            if hl_tr is None
            else f"poluvrijeme {hl_tr:.0f} dana izvan {HL_MIN:.0f}–{HL_MAX:.0f}"
        )
    if oos["n"] < MIN_OOS_TRADES:
        reasons.append(f"premalo tradeova izvan uzorka ({oos['n']} < {MIN_OOS_TRADES})")
    elif (oos["mean_pct"] or 0) <= 0:
        reasons.append("izvan uzorka prosječni trade nakon troškova ≤ 0")
    warnings: list[str] = []
    if eg_oos["stat"] >= EG_CV["10%"]:
        warnings.append("kointegracija se izvan uzorka raspala (EG p > 10 % na zadnjih 30 %)")
    if oos["n"] and oos.get("hold_days") and oos["hold_days"] >= max_hold:
        warnings.append("tradeovi uglavnom završavaju na vremenskom stopu, a ne povratkom na sredinu")
    suspicious = bool(oos["n"] and ((oos["pf"] or 0) > 2 or (oos["win"] or 0) > 0.7))
    passed = not reasons
    if passed:
        verdict = "ISPLATIVO (NEPOTVRĐENO)"
    elif coint_ok and hl_ok:
        verdict = "STATISTIČKI DA, TRGOVINSKI NE"
    else:
        verdict = "NE ISPLATI SE"
    years = n / periods_per_year
    return {
        "ok": True,
        "n_obs": n,
        "years": round(years, 1),
        "train_obs": cut,
        "tests": tests,
        "oos": oos,
        "train": trade_stats(tr_trades),
        "hold_estimate_days": round(hl_tr, 1) if hl_tr else None,
        "verdict": verdict,
        "passed": passed,
        "reasons": reasons,
        "warnings": warnings,
        "suspicious": suspicious,
        "rule": f"ulaz |z| ≥ {ENTRY_Z:g}, izlaz z = {EXIT_Z:g}, stop |z| ≥ {STOP_Z:g}, vremenski stop {max_hold} dana",
        "spread_tail": [round(float(v), 3) for v in ((s_oos - mu) / sd)[-120:]],
    }


def holding_profile(lp: np.ndarray, horizons: dict[str, int] | None = None) -> dict:
    """Historical distribution of buy-and-hold returns for several holding periods (overlapping windows).

    Descriptive only: this is what holding the instrument returned in the past, not a forecast.
    """
    horizons = horizons or {"1 mj": 21, "3 mj": 63, "6 mj": 126, "1 god": 252, "2 god": 504}
    lp = np.asarray(lp, float)
    out: list[dict[str, Any]] = []
    for label, h in horizons.items():
        if len(lp) <= h + 20:
            out.append({"horizon": label, "days": h, "n_indep": 0})
            continue
        r = np.exp(lp[h:] - lp[:-h]) - 1
        out.append(
            {
                "horizon": label,
                "days": h,
                "n_indep": int(len(lp) // h),
                "median_pct": round(float(np.median(r) * 100), 1),
                "p10_pct": round(float(np.percentile(r, 10) * 100), 1),
                "p90_pct": round(float(np.percentile(r, 90) * 100), 1),
                "positive": round(float((r > 0).mean()), 2),
            }
        )
    usable = [o for o in out if o.get("n_indep", 0) >= 4 and o["p90_pct"] != o["p10_pct"]]
    best = None
    if usable:
        # horizon with the best ratio of median gain to the 10-90 spread (risk) and at least 60 % positive windows
        cand = [o for o in usable if o["positive"] >= 0.6 and o["median_pct"] > 0]
        if cand:
            best = max(cand, key=lambda o: o["median_pct"] / (o["p90_pct"] - o["p10_pct"]))["horizon"]
    return {"horizons": out, "suggested": best, "years": round(len(lp) / 252, 1)}
