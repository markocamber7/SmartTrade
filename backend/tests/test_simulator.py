"""Sanity tests of the simulator on hand-built candles (protocol §3.1.8)."""

import pytest

from engine.costs import ZERO_COST, CostModel
from engine.signals import Signal
from engine.simulator import run_signal, simulate
from tests.engine_helpers import make_bars, mirror

FLAT = [100, 100.5, 99.5, 100]


def long_sig(**kw):
    base = dict(i=0, direction=1, entry_type="market", entry=100.0, stop=99.0, target=102.0, exit_at_day_end=False)
    base.update(kw)
    return Signal(**base)


def test_long_target_hit():
    bars = make_bars([FLAT, [100, 100.5, 99.5, 100.2], [100.2, 102.5, 100.1, 102.2]])
    out = run_signal(bars, long_sig(), ZERO_COST)
    assert out.status == "closed" and out.trade.exit_reason == "tp"
    assert out.trade.r == pytest.approx(2.0)
    assert out.trade.fill_i == 1 and out.trade.exit_i == 2


def test_long_stop_hit():
    bars = make_bars([FLAT, [100, 100.5, 99.5, 100.2], [100.2, 100.3, 98.5, 98.8]])
    out = run_signal(bars, long_sig(), ZERO_COST)
    assert out.trade.exit_reason == "sl" and out.trade.r == pytest.approx(-1.0)


def test_stop_wins_when_both_in_same_bar():
    bars = make_bars([FLAT, [100, 100.4, 99.6, 100], [100, 103, 98, 101]])
    out = run_signal(bars, long_sig(), ZERO_COST)
    assert out.trade.exit_reason == "sl" and out.trade.r == pytest.approx(-1.0)


def test_entry_bar_only_stop_counts():
    # fill bar reaches the target -> ignored; next bar hits the stop
    bars = make_bars([FLAT, [100, 102.5, 99.5, 100], [100, 100.2, 98.9, 99]])
    out = run_signal(bars, long_sig(), ZERO_COST)
    assert out.trade.exit_reason == "sl"
    # fill bar touching the stop is a loss even though the target is also touched
    bars2 = make_bars([FLAT, [100, 102.5, 98.5, 101]])
    assert run_signal(bars2, long_sig(), ZERO_COST).trade.exit_reason == "sl"


def test_gap_through_stop_fills_at_open():
    bars = make_bars([FLAT, [100, 100.4, 99.6, 100], [98.0, 98.2, 97.5, 98]])
    out = run_signal(bars, long_sig(), ZERO_COST)
    assert out.trade.exit_fill == pytest.approx(98.0) and out.trade.r == pytest.approx(-2.0)


def test_break_even_activates_next_bar():
    # bar 2 reaches +1R and dips back to entry in the same bar -> stop still original (no BE exit)
    # bar 3 returns to entry -> exit at break-even
    bars = make_bars(
        [FLAT, [100, 100.3, 99.7, 100], [100, 101.2, 100.0, 100.5], [100.5, 100.6, 99.8, 99.9], [99.9, 100, 98.5, 99]]
    )
    out = run_signal(bars, long_sig(be_at_r=1.0), ZERO_COST)
    assert out.trade.exit_reason == "be" and out.trade.exit_i == 3
    assert out.trade.r == pytest.approx(0.0)
    # without BE the same path is a full loss
    assert run_signal(bars, long_sig(), ZERO_COST).trade.r == pytest.approx(-1.0)


def test_short_is_mirror_of_long():
    path = [FLAT, [100, 100.5, 99.6, 100.3], [100.3, 101.2, 100.1, 101.0], [101, 102.4, 100.9, 102.1]]
    bars = make_bars(path)
    lo = run_signal(bars, long_sig(be_at_r=1.0), ZERO_COST)
    mb = mirror(bars)
    so = run_signal(
        mb,
        Signal(
            i=0,
            direction=-1,
            entry_type="market",
            entry=100.0,
            stop=101.0,
            target=98.0,
            exit_at_day_end=False,
            be_at_r=1.0,
        ),
        ZERO_COST,
    )
    assert lo.trade.r == pytest.approx(so.trade.r)
    assert lo.trade.exit_i == so.trade.exit_i and lo.trade.exit_reason == so.trade.exit_reason


def test_short_stop_uses_ask():
    # short: stop at 101; bid high only 100.95 but ask (bid + 0.1 spread) = 101.05 -> stopped
    bars = make_bars([FLAT, [100, 100.4, 99.6, 100], [100, 100.95, 99.9, 100.5]])
    cost = CostModel(spread=0.1, slippage=0.0, pip=0.01)
    sig = Signal(i=0, direction=-1, entry_type="market", entry=100.0, stop=101.0, target=98.0, exit_at_day_end=False)
    out = run_signal(bars, sig, cost)
    assert out.trade.exit_reason == "sl"


def test_costs_reduce_r_exactly():
    bars = make_bars([FLAT, [100, 100.5, 99.5, 100.2], [100.2, 102.5, 100.1, 102.2]])
    cost = CostModel(spread=0.1, slippage=0.05, pip=0.01)
    out = run_signal(bars, long_sig(), cost)
    # buy at ask open + slip = 100.15, sell at target 102 (limit, no slip) -> (102 - 100.15) / 1
    assert out.trade.r == pytest.approx(1.85)


def test_limit_fill_expiry_and_cancel():
    sig = long_sig(entry_type="limit", entry=99.5, stop=99.0, target=100.5, expiry=2)
    never = make_bars([FLAT, [100, 100.2, 99.8, 100], [100, 100.2, 99.8, 100], [100, 100.2, 99.8, 100]])
    assert run_signal(never, sig, ZERO_COST).status == "expired"
    cancel = make_bars([FLAT, [100, 100.6, 99.8, 100.5], [100.5, 100.6, 99.4, 99.6]])
    assert run_signal(cancel, sig, ZERO_COST).status == "cancelled"
    fill = make_bars([FLAT, [100, 100.2, 99.45, 99.6], [99.6, 100.7, 99.55, 100.6]])
    out = run_signal(fill, sig, ZERO_COST)
    assert out.trade.entry_fill == pytest.approx(99.5) and out.trade.r == pytest.approx(2.0)


def test_day_end_exit_and_pending():
    bars = make_bars(
        [FLAT, [100, 100.3, 99.8, 100.2], [100.2, 100.4, 100, 100.3], [100.3, 100.4, 100, 100.1]], day=[0, 0, 0, 1]
    )
    bars.ny_hour[:] = [16.85, 16.9167, 17.0, 17.0833]  # bar 2 closes at 17:00 New York = end of trading day
    out = run_signal(bars, long_sig(exit_at_day_end=True), ZERO_COST)
    assert out.trade.exit_reason == "day_end" and out.trade.exit_i == 2
    assert out.trade.exit_fill == pytest.approx(100.3)
    # missing 17:00 bar -> exit at the open of the first bar of the new day
    gap = make_bars([FLAT, [100, 100.3, 99.8, 100.2], [100.25, 100.4, 100, 100.3]], day=[0, 0, 1])
    out2 = run_signal(gap, long_sig(exit_at_day_end=True), ZERO_COST)
    assert out2.trade.exit_reason == "day_end" and out2.trade.exit_fill == pytest.approx(100.25)
    assert run_signal(make_bars([FLAT]), long_sig(), ZERO_COST).status == "pending"
    open_ = run_signal(make_bars([FLAT, [100, 100.3, 99.8, 100.2]]), long_sig(), ZERO_COST)
    assert open_.status == "open"


def test_partial_take_profit():
    bars = make_bars([FLAT, [100, 100.3, 99.8, 100.2], [100.2, 101.2, 100.1, 101], [101, 101.1, 98.5, 98.7]])
    out = run_signal(bars, long_sig(partial_at_r=1.0, partial_frac=0.5), ZERO_COST)
    # half at +1R, half stopped at -1R
    assert out.trade.r == pytest.approx(0.0)


def test_trailing_stop():
    bars = make_bars([FLAT, [100, 100.3, 99.8, 100.2], [100.2, 103, 100.1, 102.8], [102.8, 102.9, 101.5, 101.6]])
    out = run_signal(bars, long_sig(target=None, trail_atr=1.0), ZERO_COST)
    assert out.trade.exit_reason == "trail" and out.trade.exit_fill == pytest.approx(102.0)


def test_one_at_a_time():
    bars = make_bars([FLAT, [100, 100.5, 99.5, 100.2], [100.2, 100.4, 100.1, 100.3], [100.2, 102.5, 100.1, 102.2]])
    s1 = long_sig(i=0)
    s2 = long_sig(i=1)  # arrives while s1 is open -> ignored
    trades, _ = simulate(bars, [s1, s2], ZERO_COST)
    assert len(trades) == 1


def test_time_exit_on_fill_bar_when_max_hold_zero():
    bars = make_bars([FLAT, [100, 100.5, 99.5, 100.3], [100.3, 100.4, 100.1, 100.2]])
    out = run_signal(bars, long_sig(target=None, max_hold=0), ZERO_COST)
    assert out.trade.exit_reason == "time" and out.trade.exit_i == 1 and out.trade.r == pytest.approx(0.3)
