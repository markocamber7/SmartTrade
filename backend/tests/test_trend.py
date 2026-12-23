import numpy as np
import pandas as pd

from engine.trend import backtest, monthly_positions


def _rets(n=900, drift=0.001, seed=0):
    idx = pd.bdate_range("2010-01-01", periods=n)
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"DEXUSEU": rng.normal(drift, 0.003, n), "NASDAQCOM": rng.normal(-drift, 0.003, n)}, index=idx)


def test_signal_follows_past_trend():
    pos = monthly_positions(_rets()).dropna()
    assert (pos["DEXUSEU"] > 0).all() and (pos["NASDAQCOM"] < 0).all()


def test_no_lookahead():
    r = _rets()
    full = backtest(r).daily
    cut = r.index[700]
    part = backtest(r.loc[:cut]).daily
    common = part.index[part.index < cut]
    assert np.allclose(full.loc[common], part.loc[common])


def test_costs_reduce_returns():
    r = _rets()
    assert backtest(r, costs=True).monthly.sum() < backtest(r, costs=False).monthly.sum()
