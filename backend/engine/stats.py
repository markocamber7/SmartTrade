"""Trade statistics, bootstrap confidence intervals and multiple-testing corrections."""

from __future__ import annotations

import math

import numpy as np


def max_drawdown_r(r: np.ndarray) -> float:
    if len(r) == 0:
        return 0.0
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float(np.max(peak - eq))


def bootstrap_ci(r: np.ndarray, n_boot: int = 5000, alpha: float = 0.05, seed: int = 7) -> tuple[float, float]:
    if len(r) < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(r), size=(n_boot, len(r)))
    means = r[idx].mean(axis=1)
    return float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def p_value_positive_mean(r: np.ndarray) -> float:
    """One-sided p-value for H0: mean R <= 0 (normal approximation of the t statistic; n >= 30 is required anyway)."""
    n = len(r)
    if n < 2:
        return 1.0
    sd = float(np.std(r, ddof=1))
    if sd == 0:
        return 0.0 if r.mean() > 0 else 1.0
    z = float(r.mean()) / (sd / math.sqrt(n))
    return 0.5 * math.erfc(z / math.sqrt(2))


def summarize(r: np.ndarray, with_ci: bool = True) -> dict:
    r = np.asarray(r, dtype=float)
    n = len(r)
    if n == 0:
        return {
            "n": 0,
            "win": None,
            "mean_r": None,
            "sum_r": 0.0,
            "pf": None,
            "max_dd_r": 0.0,
            "ci": [None, None],
            "p": 1.0,
        }
    gains, losses = r[r > 0].sum(), -r[r < 0].sum()
    ci = bootstrap_ci(r) if with_ci else (float("nan"), float("nan"))
    return {
        "n": int(n),
        "win": float(np.mean(r > 0)),
        "mean_r": float(r.mean()),
        "sum_r": float(r.sum()),
        "pf": float(gains / losses) if losses > 0 else None,
        "max_dd_r": max_drawdown_r(r),
        "ci": [ci[0], ci[1]],
        "p": p_value_positive_mean(r),
    }


def benjamini_hochberg(pvals: list[float] | np.ndarray, q: float = 0.05) -> tuple[np.ndarray, np.ndarray]:
    """Returns (reject mask, BH-adjusted p-values)."""
    p = np.asarray(pvals, dtype=float)
    m = len(p)
    if m == 0:
        return np.zeros(0, bool), np.zeros(0)
    order = np.argsort(p)
    ranked = p[order] * m / (np.arange(m) + 1)
    adj_sorted = np.minimum.accumulate(ranked[::-1])[::-1]
    adj = np.empty(m)
    adj[order] = np.minimum(adj_sorted, 1.0)
    return adj <= q, adj
