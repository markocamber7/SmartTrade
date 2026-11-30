"""Null-hypothesis data: random walk on the *real* timestamp grid with real time-of-week volatility.

There is no exploitable structure in it, so every "winner" found on it is a false discovery.

``substeps`` controls the intra-minute discretisation. With a coarse path (e.g. 4 sub-steps) stops filled exactly at
their level ignore the overshoot of the discrete process, which hands bracket trades a small artificial edge
(measured: +0.038 R vs +0.008 R with 64 sub-steps, see tests/test_null_drift.py and docs/STRATEGY_REPORT.md).
32 sub-steps keep that artefact negligible.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def random_walk_like(m1: pd.DataFrame, seed: int, substeps: int = 32) -> pd.DataFrame:
    lr = np.log(m1["close"]).diff()
    gap = m1.index.to_series().diff().dt.total_seconds().fillna(60) / 60.0
    per_min = (lr / np.sqrt(gap)).replace([np.inf, -np.inf], np.nan)
    mow = (m1.index.dayofweek * 1440 + m1.index.hour * 60 + m1.index.minute).to_numpy()
    sd_by_mow = pd.Series(per_min.to_numpy()).groupby(mow).std().reindex(range(7 * 1440)).ffill().bfill().to_numpy()
    sigma = sd_by_mow[mow] * np.sqrt(gap.to_numpy())
    rng = np.random.default_rng(seed)
    n = len(m1)
    steps = rng.normal(0.0, 1.0, size=(n, substeps)) * (sigma[:, None] / np.sqrt(substeps))
    path = np.cumsum(steps, axis=1)  # intra-minute log path relative to the bar open
    close_lr = path[:, -1]
    open_level = np.concatenate([[0.0], np.cumsum(close_lr)[:-1]])
    p0 = float(m1["close"].iloc[0])
    o = p0 * np.exp(open_level)
    c = p0 * np.exp(open_level + close_lr)
    h = p0 * np.exp(open_level + np.maximum(path.max(axis=1), 0.0))
    l = p0 * np.exp(open_level + np.minimum(path.min(axis=1), 0.0))
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c}, index=m1.index)
