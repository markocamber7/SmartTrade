"""Kvantitativne financije: classic quant tests, numpy + stdlib only (pre-registered in docs/EXPERIMENTS.md, Krug 25).

- variance_ratio: Lo-MacKinlay (1988) VR(q) with the heteroskedasticity-robust z*
- mean_reversion_backtest: z = (P - SMA20)/sd20, fade |z| > 2, exit at z = 0
- ts_momentum / xs_momentum: Jegadeesh-Titman style time-series and cross-sectional momentum
- realised_vol, har_rv: Andersen et al. (2003) realised variance and Corsi (2009) HAR-RV forecast
- deflated_sharpe: Bailey & Lopez de Prado (2014)
- kelly: f* = (b·p - q)/b
- hawkes_fit: exponential-kernel Hawkes process by maximum likelihood (branching ratio n = alpha/beta)
"""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

N01 = NormalDist()
TRAIN_SHARE = 0.7


def _p_two(z: float) -> float:
    return 2 * (1 - N01.cdf(abs(z)))


def _p_one(z: float) -> float:
    return 1 - N01.cdf(z)


def variance_ratio(lp: np.ndarray, q: int) -> dict:
    """VR(q) on log prices; VR < 1 = mean reversion, > 1 = trending. z* robust to heteroskedasticity."""
    x = np.diff(np.asarray(lp, float))
    n = len(x)
    if n < 10 * q:
        return {"q": q, "vr": None}
    mu = x.mean()
    var1 = ((x - mu) ** 2).sum() / (n - 1)
    xq = np.asarray(lp[q:]) - np.asarray(lp[:-q])
    m = q * (n - q + 1) * (1 - q / n)
    varq = ((xq - q * mu) ** 2).sum() / m
    vr = varq / var1
    dev2 = (x - mu) ** 2
    denom = dev2.sum() ** 2
    theta = 0.0
    for j in range(1, q):
        delta = n * float((dev2[j:] * dev2[:-j]).sum()) / denom
        theta += (2 * (q - j) / q) ** 2 * delta
    z = math.sqrt(n) * (vr - 1) / math.sqrt(theta) if theta > 0 else 0.0
    return {"q": q, "vr": round(float(vr), 3), "z": round(z, 2), "p": round(_p_two(z), 4)}


def autocorr(x: np.ndarray, lags: int = 10) -> list[float]:
    x = np.asarray(x, float) - np.mean(x)
    d = float(x @ x)
    return [round(float(x[k:] @ x[:-k]) / d, 4) if d > 0 else 0.0 for k in range(1, lags + 1)]


def _trade_summary(rets: list[float], hold: list[int]) -> dict:
    r = np.asarray(rets, float)
    if not len(r):
        return {"n": 0, "total_pct": 0.0}
    t = r.mean() / (r.std(ddof=1) / math.sqrt(len(r))) if len(r) > 2 and r.std(ddof=1) > 0 else 0.0
    gains, losses = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": len(r),
        "total_pct": round(float(math.exp(r.sum()) - 1) * 100, 2),
        "mean_pct": round(float(r.mean() * 100), 3),
        "win": round(float((r > 0).mean()), 3),
        "pf": round(float(gains / losses), 2) if losses > 0 else None,
        "hold": round(float(np.mean(hold)), 1) if hold else None,
        "p": round(_p_one(t), 4),
    }


def mean_reversion_backtest(lp: np.ndarray, cost: float, window: int = 20, entry: float = 2.0) -> dict:
    """Decision on close t from data up to t (rolling stats include t), filled at close t; costs per round trip."""
    lp = np.asarray(lp, float)
    n = len(lp)
    if n < window * 5:
        return {"ok": False}
    z = np.full(n, np.nan)
    for t in range(window - 1, n):
        w = lp[t - window + 1 : t + 1]
        sd = w.std(ddof=1)
        z[t] = (lp[t] - w.mean()) / sd if sd > 0 else 0.0
    cut = int(n * TRAIN_SHARE)
    out = {}
    for name, (a, b) in {"train": (window, cut), "oos": (cut, n)}.items():
        rets, hold, pos, i0 = [], [], 0, 0
        for t in range(a, b):
            if pos == 0:
                if z[t] > entry:
                    pos, i0 = -1, t
                elif z[t] < -entry:
                    pos, i0 = 1, t
            elif (pos == 1 and z[t] >= 0) or (pos == -1 and z[t] <= 0) or t == b - 1:
                rets.append(pos * (lp[t] - lp[i0]) - cost)
                hold.append(t - i0)
                pos = 0
        out[name] = _trade_summary(rets, hold)
    return {"ok": True, **out}


def ts_momentum(lp_daily: np.ndarray, cost: float, lookback: int = 252, skip: int = 21, rebalance: int = 21) -> dict:
    """Time-series momentum: sign of the 12-1 month return, monthly; long/flat and long/short vs buy & hold."""
    lp = np.asarray(lp_daily, float)
    n = len(lp)
    if n < lookback + 3 * rebalance:
        return {"ok": False}
    cut = int(n * TRAIN_SHARE)
    res: dict = {"ok": True}
    for name, (a, b) in {"train": (lookback, cut), "oos": (max(cut, lookback), n)}.items():
        ls, lf, bh, prev = [], [], [], 0
        for t in range(a, b - rebalance, rebalance):
            sig = 1 if lp[t - skip] - lp[t - lookback] > 0 else -1
            r = lp[t + rebalance] - lp[t]
            c = cost * abs(sig - prev) / 2 if prev else cost / 2
            ls.append(sig * r - c)
            lf.append((r if sig > 0 else 0.0) - (cost / 2 if sig != prev else 0.0))
            bh.append(r)
            prev = sig
        yrs = max((b - a) / 252, 1e-9)

        def ann(x: list[float], yrs: float = yrs) -> dict:
            arr = np.asarray(x)
            sr = (
                arr.mean() / arr.std(ddof=1) * math.sqrt(252 / rebalance) if len(arr) > 2 and arr.std(ddof=1) > 0 else 0
            )
            return {"cagr_pct": round((math.exp(arr.sum() / yrs) - 1) * 100, 2), "sharpe": round(float(sr), 2)}

        res[name] = {"long_short": ann(ls), "long_flat": ann(lf), "buy_hold": ann(bh), "periods": len(ls)}
    return res


def xs_momentum(lp: dict[str, np.ndarray], cost: float, lookback: int = 126, hold: int = 7, q: float = 0.2) -> dict:
    """Cross-sectional: rank by past `lookback` return, long top q / short bottom q, rebalance every `hold` days.

    lp: aligned log-price arrays (same dates). Equal-weight market as benchmark.
    """
    names = list(lp)
    P = np.column_stack([lp[k] for k in names])
    n, m = P.shape
    k = max(1, int(round(m * q)))
    cut = int(n * TRAIN_SHARE)
    res: dict = {"ok": True, "assets": m}
    for name, (a, b) in {"train": (lookback, cut), "oos": (max(cut, lookback), n)}.items():
        ls: list[float] = []
        mkt: list[float] = []
        prev_long: set[int] = set()
        prev_short: set[int] = set()
        for t in range(a, b - hold, hold):
            past = P[t] - P[t - lookback]
            ok = np.isfinite(past) & np.isfinite(P[t + hold])
            idx = np.where(ok)[0]
            if len(idx) < 2 * k:
                continue
            order = idx[np.argsort(past[idx])]
            longs, shorts = set(order[-k:]), set(order[:k])
            fwd = P[t + hold] - P[t]
            turnover = (len(longs - prev_long) + len(shorts - prev_short)) / (2 * k)
            ls.append(0.5 * (np.mean(fwd[list(longs)]) - np.mean(fwd[list(shorts)])) - cost * turnover)
            mkt.append(float(np.mean(fwd[idx])))
            prev_long, prev_short = longs, shorts
        arr, mk = np.asarray(ls), np.asarray(mkt)
        per_year = 365 / hold
        sr = arr.mean() / arr.std(ddof=1) * math.sqrt(per_year) if len(arr) > 2 and arr.std(ddof=1) > 0 else 0.0
        tstat = arr.mean() / (arr.std(ddof=1) / math.sqrt(len(arr))) if len(arr) > 2 and arr.std(ddof=1) > 0 else 0.0
        res[name] = {
            "periods": len(arr),
            "mean_pct": round(float(arr.mean() * 100), 3) if len(arr) else None,
            "sharpe": round(float(sr), 2),
            "p": round(_p_one(tstat), 4),
            "market_mean_pct": round(float(mk.mean() * 100), 3) if len(mk) else None,
        }
    return res


def realised_vol(lp_intraday: np.ndarray, day_ids: np.ndarray, every: int = 1) -> np.ndarray:
    """Daily realised variance Σ r² from intraday log prices sampled every `every` bars; one value per day."""
    lp = np.asarray(lp_intraday, float)[::every]
    d = np.asarray(day_ids)[::every]
    r = np.diff(lp)
    same = d[1:] == d[:-1]
    r2 = np.where(same, r**2, 0.0)
    days, inv = np.unique(d[1:], return_inverse=True)
    out = np.zeros(len(days))
    np.add.at(out, inv, r2)
    return out


def har_rv(rv: np.ndarray) -> dict:
    """HAR-RV (Corsi 2009): RV_t+1 = b0 + b1 RV_t + b5 mean(RV_t-4..t) + b22 mean(RV_t-21..t); OOS vs naive RV_t."""
    rv = np.asarray(rv, float)
    n = len(rv)
    if n < 120:
        return {"ok": False}
    rows, tgt = [], []
    for t in range(21, n - 1):
        rows.append([1.0, rv[t], rv[t - 4 : t + 1].mean(), rv[t - 21 : t + 1].mean()])
        tgt.append(rv[t + 1])
    X, y = np.asarray(rows), np.asarray(tgt)
    cut = int(len(y) * TRAIN_SHARE)
    beta, *_ = np.linalg.lstsq(X[:cut], y[:cut], rcond=None)
    pred, naive, yt = X[cut:] @ beta, X[cut:, 1], y[cut:]
    ss = float(((yt - y[:cut].mean()) ** 2).sum())
    mse_h, mse_n = float(((yt - pred) ** 2).mean()), float(((yt - naive) ** 2).mean())
    return {
        "ok": True,
        "n_test": len(yt),
        "beta": [round(float(b), 4) for b in beta],
        "oos_r2": round(1 - float(((yt - pred) ** 2).sum()) / ss, 3) if ss > 0 else None,
        "mse_ratio_vs_naive": round(mse_h / mse_n, 3) if mse_n > 0 else None,
    }


def expected_max_sharpe(n_trials: int, sr_std: float) -> float:
    """E[max SR] over N independent trials with SR ~ N(0, sr_std²) (Bailey & Lopez de Prado)."""
    g = 0.5772156649
    if n_trials < 2:
        return 0.0
    return sr_std * ((1 - g) * N01.inv_cdf(1 - 1 / n_trials) + g * N01.inv_cdf(1 - 1 / (n_trials * math.e)))


def deflated_sharpe(sr: float, t: int, skew: float, kurt: float, n_trials: int, sr_std: float) -> dict:
    """sr per observation (not annualised); kurt is the plain (non-excess) kurtosis."""
    sr0 = expected_max_sharpe(n_trials, sr_std)
    den = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if t < 2 or den <= 0:
        return {"dsr": None, "sr0": round(sr0, 4)}
    z = (sr - sr0) * math.sqrt(t - 1) / math.sqrt(den)
    return {"dsr": round(N01.cdf(z), 4), "sr0": round(sr0, 4), "sr": round(sr, 4), "t": t, "n_trials": n_trials}


def kelly(win: float, payoff: float) -> float:
    """f* = (b·p - q)/b, never below zero (no edge = do not bet)."""
    if payoff <= 0:
        return 0.0
    return max(0.0, (payoff * win - (1 - win)) / payoff)


# ---------------------------------------------------------------- Hawkes
def hawkes_loglik(params: np.ndarray, times: np.ndarray, horizon: float) -> float:
    mu, alpha, beta = np.exp(params)
    if alpha >= beta:  # non-stationary region is excluded
        return -1e18
    ll, a_rec, prev = 0.0, 0.0, None
    for t in times:
        if prev is not None:
            a_rec = math.exp(-beta * (t - prev)) * (1 + a_rec)
        lam = mu + alpha * a_rec
        ll += math.log(lam)
        prev = t
    ll -= mu * horizon + (alpha / beta) * float(np.sum(1 - np.exp(-beta * (horizon - times))))
    return ll


def _nelder_mead(f, x0: np.ndarray, iters: int = 400) -> np.ndarray:  # noqa: ANN001
    n = len(x0)
    pts = [x0] + [x0 + np.eye(n)[i] * 0.5 for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = np.argsort(vals)
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        c = np.mean(pts[:-1], axis=0)
        xr = c + (c - pts[-1])
        fr = f(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1])
            fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c)
            fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0] + 0.5 * (p - pts[0]) for p in pts]
                vals = [f(p) for p in pts]
    return pts[int(np.argmin(vals))]


def hawkes_fit(times: np.ndarray, horizon: float) -> dict:
    """Fit on event times (in hours from start). Returns mu, alpha, beta, branching ratio, AIC gain vs Poisson."""
    times = np.asarray(times, float)
    if len(times) < 20:
        return {"ok": False, "n": len(times)}
    rate = len(times) / horizon
    x0 = np.log([rate * 0.5, 0.5, 1.0])
    best = _nelder_mead(lambda p: -hawkes_loglik(p, times, horizon), x0)
    mu, alpha, beta = np.exp(best)
    ll = hawkes_loglik(best, times, horizon)
    ll_p = len(times) * math.log(rate) - rate * horizon
    return {
        "ok": True,
        "n": len(times),
        "mu_per_h": round(float(mu), 5),
        "alpha": round(float(alpha), 4),
        "beta": round(float(beta), 4),
        "branching": round(float(alpha / beta), 3),
        "decay_hours": round(float(math.log(2) / beta), 2),
        "loglik": round(ll, 1),
        "loglik_poisson": round(ll_p, 1),
        "params": best.tolist(),
    }


def hawkes_oos(times: np.ndarray, horizon: float) -> dict:
    """Fit on the first 70 % of the period, compare out-of-sample log-likelihood per event with Poisson."""
    times = np.asarray(times, float)
    cut_t = horizon * TRAIN_SHARE
    tr, te = times[times < cut_t], times[times >= cut_t] - cut_t
    fit = hawkes_fit(tr, cut_t)
    if not fit.get("ok") or len(te) < 10:
        return {"ok": False, **fit}
    rate = len(tr) / cut_t
    ll_h = hawkes_loglik(np.array(fit["params"]), te, horizon - cut_t)
    ll_p = len(te) * math.log(rate) - rate * (horizon - cut_t)
    return {**fit, "oos_events": len(te), "oos_ll_gain_per_event": round((ll_h - ll_p) / len(te), 3)}
