import numpy as np

from engine.costs import ZERO_COST
from engine.strategies.context import Context
from engine.strategies.families import detect_cvd_div, detect_delta_climax
from tests.engine_helpers import make_bars


def _ctx(ohlc, v, vb):
    b = make_bars(ohlc)
    b.v, b.vb = np.asarray(v, float), np.asarray(vb, float)
    return Context({"M5": b}, ZERO_COST)


def test_cvd_divergence_long():
    # 25 flat bars with steady selling, then a new low that sellers did not push (buying delta) and a rejection close
    ohlc = [[100, 100.5, 99.5, 100]] * 25 + [[100, 100.2, 99.0, 100.1]]
    v = [10] * 26
    vb = [3] * 25 + [9]  # delta: -4 each bar, then +8 -> CVD rises while price makes a new low
    st = detect_cvd_div(_ctx(ohlc, v, vb), {"tf": "M5", "session": "all"})
    assert [(s.i, s.direction, s.stop) for s in st] == [(25, 1, 99.0)]


def test_no_signal_without_volume():
    b = make_bars([[100, 100.5, 99.5, 100]] * 30)
    assert detect_cvd_div(Context({"M5": b}, ZERO_COST), {"tf": "M5", "session": "all"}) == []


def test_delta_climax_absorption():
    rng = np.random.default_rng(0)
    n = 130
    ohlc = [[100, 100.5, 99.5, 100]] * (n - 1) + [[100, 100.3, 99.0, 100.2]]
    v = np.full(n, 100.0)
    vb = 50 + rng.normal(0, 2, n)
    vb[-1] = 5  # huge selling delta, but the bar closes near its high -> absorbed
    st = detect_delta_climax(_ctx(ohlc, v, vb), {"tf": "M5", "session": "all"})
    assert st and st[-1].i == n - 1 and st[-1].direction == 1
