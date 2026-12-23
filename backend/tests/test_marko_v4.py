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

    assert BL.to_config("marko_v4", {"kz": "none"}) == V4 and "marko_v4" in BL.INTRADAY_ONLY
    assert BL.to_config("marko_v4", {}).params["kz"] == "ldn_ny"  # app default = round 30 (killzones)
    assert US.PEERS["EURUSD"] == "GBPUSD" and US.PEERS["US100"] == "US500" and "marko_v4" in US.NEEDS_PEER


def test_killzone_and_qt_helpers():
    assert F.v4_killzone_end("ldn_ny", 8.0) is None and F.v4_killzone_end("ldn_ny", 8.0833) == 11.0
    assert F.v4_killzone_end("ldn_ny", 11.0) == 11.0 and F.v4_killzone_end("ldn_ny", 12.0) is None
    assert F.v4_killzone_end("ldn_ny", 15.5) == 16.0 and F.v4_killzone_end(None, 9.0) is None
    assert F.qt_quarters(18.0) == (1, 1) and F.qt_quarters(2.9) == (2, 2) and F.qt_quarters(9.0) == (3, 3)


@pytest.mark.slow
def test_marko_v4_killzone_entries_inside():
    from lab.run import build_contexts

    ctxs = build_contexts("real", [2024])
    e = ctxs["EURUSD"]
    kz = StrategyConfig("marko_v4", {**V4.params, "kz": "ldn_ny"})
    b = e.bars["M5"]
    sigs = generate_signals(e, kz)
    assert sigs
    for s in sigs:
        assert F.v4_killzone_end("ldn_ny", float(b.zg_hour[s.i])) == s.window_end_hour
