"""ict_marko must be causal: a signal found on the full history must also be found when the data ends at that bar."""

import numpy as np
import pytest

from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals
from lab.experiments import ICT_MARKO
from lab.run import build_contexts

V3 = StrategyConfig("ict_marko_v3", dict(tf="M5", session="zg", be=False, exit="htf_liq"))


def _truncate(ctx: Context, t_close: int) -> Context:
    bars = {}
    for tf, b in ctx.bars.items():
        n = int(np.searchsorted(b.ct, t_close, side="right"))  # only bars fully closed at the decision time
        bars[tf] = b.slice(0, n)
    return Context(bars, ctx.cost)


@pytest.mark.slow
def test_ict_marko_no_lookahead():
    ctxs = build_contexts("real", [2023])
    e, g = ctxs["EURUSD"], ctxs["GBPUSD"]
    full = generate_signals(e, ICT_MARKO)
    assert len(full) >= 10
    b = e.bars["M5"]
    rng = np.random.default_rng(1)
    for s in rng.choice(full, size=8, replace=False):
        cut = int(b.ct[s.i])  # data available at the decision time
        te, tg = _truncate(e, cut), _truncate(g, cut)
        te.peer, tg.peer = tg, te
        got = [x for x in generate_signals(te, ICT_MARKO) if x.i == s.i]
        assert len(got) == 1, f"signal at {s.i} not reproducible from past data"
        assert got[0].entry == pytest.approx(s.entry) and got[0].stop == pytest.approx(s.stop)
        assert got[0].target == pytest.approx(s.target)


@pytest.mark.slow
def test_ict_marko_v3_no_lookahead():
    ctxs = build_contexts("real", [2024, 2025])
    e, g = ctxs["EURUSD"], ctxs["GBPUSD"]
    full = generate_signals(e, V3)
    assert len(full) >= 5
    b = e.bars["M5"]
    for s in full[-5:]:
        cut = int(b.ct[s.i])
        te, tg = _truncate(e, cut), _truncate(g, cut)
        te.peer, tg.peer = tg, te
        got = [x for x in generate_signals(te, V3) if x.i == s.i]
        assert len(got) == 1 and got[0].entry == pytest.approx(s.entry) and got[0].stop == pytest.approx(s.stop)
