import numpy as np

from app.services.risk import max_drawdown, score_risk


def _gbm(vol_daily: float, n: int = 300, seed: int = 1) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 100 * np.exp(np.cumsum(rng.normal(0, vol_daily, n)))


def test_max_drawdown_simple():
    assert abs(max_drawdown(np.array([100, 120, 90, 110])) - 0.25) < 1e-9


def test_low_vol_is_low_risk():
    c = _gbm(0.004)
    r = score_risk(c, np.full(len(c), 5e6), "etf")
    assert r.level == "Nizak"
    assert all(f.why for f in r.factors)
    assert all(f.what_would_change for f in r.factors)


def test_high_vol_is_high_risk():
    c = _gbm(0.05)
    r = score_risk(c, np.full(len(c), 10.0), "stock")
    assert r.level == "Visok"


def test_not_enough_data():
    r = score_risk([1.0, 1.1], None, "stock")
    assert r.level is None
    assert "Nema dovoljno" in r.summary


def test_correlation_factor_uses_benchmark():
    b = _gbm(0.01, seed=3)
    r = score_risk(b * 1.5, None, "stock", benchmark_closes=b)
    corr = next(f for f in r.factors if f.key == "correlation")
    assert corr.points == 2 and corr.value is not None and corr.value > 0.99
