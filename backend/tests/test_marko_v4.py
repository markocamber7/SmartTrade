"""Round 29 (Marko v4): higher-TF buckets from M5, SMT rule, no look-ahead, one trade per H4 FVG, app wiring."""

import numpy as np
import pandas as pd
import pytest

from engine.data import Bars
from engine.strategies import families as F
from engine.strategies.registry import StrategyConfig, generate_signals
from tests.test_marko_causal import _truncate

V4 = StrategyConfig("marko_v4", {"tf": "M5", "exit": "htf_liq", "be": False})


def _m5(lows, highs=None):
    n = len(lows)
    idx = pd.date_range("2024-03-04 00:00", periods=n, freq="5min", tz="UTC")
    lo = np.array(lows, float)
    hi = lo + 1 if highs is None else np.array(highs, float)
    df = pd.DataFrame({"open": lo + 0.5, "high": hi, "low": lo, "close": lo + 0.5}, index=idx)
    df["close_time"] = df.index + pd.Timedelta(minutes=5)
    return Bars.from_frame(df, "X", "M5")


def test_agg_buckets_from_m5():
    b = _m5(range(7))  # 00:00 .. 00:30 -> two full M15 buckets and one forming
    a = F._Agg(b, 900)
    assert len(a) == 3 and list(a.last) == [2, 5, 6] and a.last_ok == 1
    assert a.l[0] == 0 and a.h[1] == 6 and a.o[1] == 3.5 and a.c[1] == 5.5
    assert a.at(4) == 1


def test_smt_needs_exactly_one_break():
    base = [10.0] * 25
    ours = F._Agg(_m5(base[:22] + [8.0, 9.5, 10.0]), 300)  # takes the 20-bar low
    peer_hold = F._Agg(_m5(base), 300)  # holds -> SMT
    peer_break = F._Agg(_m5(base[:22] + [7.0, 9.5, 10.0]), 300)  # both break -> no SMT
    assert F.v4_smt(ours, peer_hold, 22, 24, 1) is True
    assert F.v4_smt(ours, peer_break, 22, 24, 1) is False
    assert F.v4_smt(peer_hold, ours, 22, 24, 1) is True  # either order counts
    assert F.v4_smt(ours, peer_hold, 5, 7, 1) is False  # not enough history before the touch


@pytest.mark.slow
def test_marko_v4_no_lookahead_and_one_per_fvg():
    from lab.run import build_contexts

    ctxs = build_contexts("real", [2024])
    e, g = ctxs["EURUSD"], ctxs["GBPUSD"]
    full = generate_signals(e, V4)
    assert len(full) >= 20
    zones = [s.meta["zone"] for s in full]
    assert len(zones) == len(set(zones)), "more than one trade per H4 FVG"
    for s in full:
        assert s.meta["cisd_tf"] in ("M5", "M15", "M30")
        assert (s.target - s.entry) * s.direction >= (s.entry - s.stop) * s.direction - 1e-12  # R:R >= 1
    b = e.bars["M5"]
    rng = np.random.default_rng(29)
    for s in rng.choice(full, size=6, replace=False):
        cut = int(b.ct[s.i])
        te, tg = _truncate(e, cut), _truncate(g, cut)
        te.peer, tg.peer = tg, te
        got = [x for x in generate_signals(te, V4) if x.i == s.i]
        assert len(got) == 1, f"signal at {s.i} not reproducible from past data"
        assert got[0].entry == pytest.approx(s.entry) and got[0].stop == pytest.approx(s.stop)
        assert got[0].target == pytest.approx(s.target)


def test_app_wiring():
    from app.services import backtest_lab as BL
    from app.services import user_signals as US

    cfg = BL.to_config("marko_v4", {})
    assert cfg == V4 and "marko_v4" in BL.INTRADAY_ONLY
    assert US.PEERS["EURUSD"] == "GBPUSD" and US.PEERS["US100"] == "US500" and "marko_v4" in US.NEEDS_PEER
