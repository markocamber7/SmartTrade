"""On a (near-)continuous random walk the simulator must not create an edge out of nothing."""

import numpy as np

from engine.costs import ZERO_COST, CostModel
from engine.signals import Signal
from engine.simulator import simulate
from tests.engine_helpers import make_bars


def _rw_bars(n: int, sub: int, seed: int):
    rng = np.random.default_rng(seed)
    path = np.cumsum(rng.normal(0, 1 / np.sqrt(sub), (n, sub)), axis=1)
    lvl = np.concatenate([[0], np.cumsum(path[:, -1])[:-1]])
    o = 1000 + lvl
    return make_bars(np.c_[o, o + np.maximum(path.max(1), 0), o + np.minimum(path.min(1), 0), o + path[:, -1]])


def _bracket_r(bars, cost):
    sigs = []
    for i in range(0, len(bars) - 1000, 50):
        d = 1 if (i // 50) % 2 else -1
        c = float(bars.c[i])
        sigs.append(
            Signal(
                i=i,
                direction=d,
                entry_type="market",
                entry=c,
                stop=c - d * 2.0,
                target=c + d * 4.0,
                exit_at_day_end=False,
                max_hold=10**6,
            )
        )
    trades, _ = simulate(bars, sigs, cost)
    return np.array([t.r for t in trades])


def test_no_edge_on_fine_random_walk():
    r = np.concatenate([_bracket_r(_rw_bars(30000, 64, s), ZERO_COST) for s in range(8)])
    se = r.std() / np.sqrt(len(r))
    assert r.mean() < 3 * se, (r.mean(), se)


def test_costs_make_it_negative():
    cost = CostModel(spread=0.1, slippage=0.05, pip=0.01)
    r = np.concatenate([_bracket_r(_rw_bars(30000, 64, s), cost) for s in range(8)])
    assert r.mean() < 0
