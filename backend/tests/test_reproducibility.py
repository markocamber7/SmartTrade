"""Live engine fed bar-by-bar must produce exactly the backtest's trades (no look-ahead, one code path)."""

import numpy as np
import pytest

from engine.costs import cost_for
from engine.data import Bars, load_m1, resample
from engine.live import LiveEngine
from engine.simulator import simulate
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals

CONFIGS = [
    StrategyConfig("ict_combo", dict(tf="M5", htf="H1", session="zg", exit="liq", be=False)),
    StrategyConfig("fvg_trend", dict(tf="M5", htf="H1", session="all", exit="rr2", be=True)),
    StrategyConfig("pdhl_sweep", dict(tf="M5", htf="none", session="all", exit="rr2", be=False)),
]


@pytest.fixture(scope="module")
def m5():
    m1 = load_m1("EURUSD", [2023])
    m1 = m1[(m1.index >= "2023-03-01") & (m1.index < "2023-03-11")]
    return m1, resample(m1, "M5")


@pytest.mark.slow
@pytest.mark.parametrize("cfg", CONFIGS, ids=lambda c: c.family)
def test_live_equals_backtest(m5, cfg):
    m1, m5df = m5
    bars = {tf: Bars.from_frame(resample(m1, tf), "EURUSD", tf) for tf in ["M5", "M15", "H1", "H4", "D"]}
    ctx = Context(bars, cost_for("EURUSD"))
    sigs = generate_signals(ctx, cfg)
    batch, _ = simulate(bars["M5"], sigs, ctx.cost)

    eng = LiveEngine("EURUSD", cfg, cost_for("EURUSD"), ltf_window=1500)
    for ts, row in m5df.iterrows():
        eng.on_bar(ts, row.open, row.high, row.low, row.close)
    live = eng.trades
    # every batch trade that is closed before the data ends must appear identically in the live run
    assert len(batch) > 0, "test needs at least one trade"
    key = lambda t: (t.signal.i, t.fill_i, t.exit_i, round(t.r, 10), t.exit_reason)  # noqa: E731
    assert [key(t) for t in live] == [key(t) for t in batch]
    # the decision bars announced live are exactly the batch signal bars (before one-at-a-time filtering)
    live_ready = sorted({e.signal.i for e in eng.events if e.kind == "order_ready"})
    assert live_ready == sorted({s.i for s in sigs})
    assert np.isfinite([t.r for t in live]).all()
