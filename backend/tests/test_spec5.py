"""Round 35: one test per rule of the five specified strategies (synthetic bars, exact expectations)."""

from __future__ import annotations

import copy

import numpy as np
import pandas as pd
import pytest

from lab.spec5 import common as C
from lab.spec5 import donchian as A
from lab.spec5 import meanrev as D
from lab.spec5 import momentum as M
from lab.spec5 import orb as B
from lab.spec5 import portfolio as P
from lab.spec5 import xsec as E

CFG = C.load_config()


def bars(o, h, low, c, start="2024-03-05 00:00", minutes=60, vol=None) -> pd.DataFrame:
    idx = pd.date_range(start, periods=len(c), freq=f"{minutes}min", tz="UTC")
    df = pd.DataFrame({"open": o, "high": h, "low": low, "close": c}, index=idx, dtype=float)
    df["close_time"] = df.index + pd.Timedelta(minutes=minutes)
    if vol is not None:
        df["volume"] = np.asarray(vol, dtype=float)
    return df


def flat(n, px=100.0, rng=0.5, **kw) -> pd.DataFrame:
    c = np.full(n, px)
    return bars(c, c + rng, c - rng, c, **kw)


def state(cfg=CFG, instrument="EURUSD", **kw):
    return {"open": False, "day_trades": {}, "instrument": instrument, "cfg": cfg, **kw}


# ------------------------------------------------------------------ indicators (formulas of section 1)
def test_ema_formula_alpha_and_seed():
    c = np.array([10.0, 11, 12, 13, 14])
    e = C.ema(c, 3)
    a = 2 / (3 + 1)
    ref = [10.0]
    for x in c[1:]:
        ref.append(a * x + (1 - a) * ref[-1])
    assert np.isnan(e[:2]).all() and np.allclose(e[2:], ref[2:])


def test_wilder_atr_seed_and_recursion():
    h = np.array([10, 11, 12, 13, 14.0])
    low = h - 1
    c = h - 0.5
    a = C.atr(h, low, c, 3)
    tr = C.true_range(h, low, c)
    seed = tr[:3].mean()
    assert np.isnan(a[:2]).all() and a[2] == pytest.approx(seed)
    assert a[3] == pytest.approx(seed + (tr[3] - seed) / 3)


def test_rsi_extremes_and_adx_range():
    up = np.arange(1, 60, dtype=float)
    assert C.rsi(up, 14)[-1] == pytest.approx(100.0)
    assert C.rsi(up[::-1], 14)[-1] == pytest.approx(0.0)
    x = 100 + np.cumsum(np.random.default_rng(1).normal(0, 1, 300))
    ax = C.adx(x + 1, x - 1, x, 14)
    ok = ax[~np.isnan(ax)]
    assert len(ok) > 200 and (ok >= 0).all() and (ok <= 100).all()
    trend = np.arange(300, dtype=float)
    assert C.adx(trend + 0.5, trend - 0.5, trend, 14)[-1] > 90


def test_bollinger_population_sigma():
    c = np.array([1.0, 2, 3, 4, 5])
    mid, up, lo = C.bollinger(c, 5, 2)
    assert mid[-1] == 3 and up[-1] == pytest.approx(3 + 2 * np.std(c)) and lo[-1] == pytest.approx(3 - 2 * np.std(c))


def test_highest_prev_excludes_current_bar():
    h = np.array([1.0, 5, 2, 3, 9])
    assert C.highest_prev(h, 3)[4] == 5 and C.lowest_prev(h, 3)[4] == 2


def test_regime_thresholds():
    r = CFG["regime"]
    assert [C.regime_of(x, r) for x in (30, 25, 24.9, 20, 19.9)] == [
        "trending",
        "trending",
        "transition",
        "transition",
        "ranging",
    ]


# ------------------------------------------------------------------ costs, size, engine
def test_position_size_formula_lot_rounding_and_min_lot():
    eur = CFG["contracts"]["EURUSD"]
    # 10 000 x 1 % = 100; stop 0.0020 x 100 000 per lot = 200 per lot -> 0.50 lot
    assert C.position_size(10_000, 1.0, 1.1000, 1.0980, eur) == pytest.approx(0.5)
    assert C.position_size(10_000, 1.0, 1.1000, 1.0973, eur) == pytest.approx(0.37)  # 0.3703 rounded down
    assert C.position_size(100, 1.0, 1.1000, 1.0900, eur) == 0.0  # below min lot
    xau = CFG["contracts"]["XAUUSD"]
    assert C.position_size(10_000, 1.0, 2000, 1990, xau) == pytest.approx(0.1)  # 10 $ x 100 oz


def test_costs_fixed_for_cfd_and_fraction_for_crypto():
    assert C.cost_price("EURUSD", 1.1) == pytest.approx(1.8e-4)
    assert C.cost_price("EURUSD", 1.1, 2.0) == pytest.approx(3.6e-4)
    assert C.cost_price("BTCUSDT", 50_000) == pytest.approx(90.0)


def test_bar_exit_gap_same_bar_sl_first_and_tp():
    sig = C.Signal("X", 0, "t", 1, 100, 99, 102, 1, {}, "", 0)
    pos = C.Position(sig, 1, 100, 99, 102, 0, 0, 1, 100, 100)
    assert C.bar_exit(pos, 98.5, 101, 98).reason == "SL (gap)" and C.bar_exit(pos, 98.5, 101, 98).price == 98.5
    both = C.bar_exit(pos, 100, 103, 98.9)
    assert both.reason == "SL" and both.price == 99
    tp = C.bar_exit(pos, 100, 102.5, 99.5)
    assert tp.reason == "TP" and tp.price == 102


# ------------------------------------------------------------------ A: Donchian
P_A = dict(CFG["donchian"], ema_fast=3, ema_slow=5, donchian=4, atr_period=3)


def _a_ind(c):
    c = np.asarray(c, dtype=float)
    return C.to_arrays(A.calculate_indicators(bars(c, c + 0.5, c - 0.5, c), P_A, CFG))


def test_a_long_requires_all_conditions():
    up = list(np.linspace(100, 110, 29)) + [112.0]  # breakout above the previous 4 highs (c + 0.5)
    ind = _a_ind(up)
    sig = A.generate_signal(ind, 29, state(), P_A)
    assert sig is not None and sig.direction == 1
    assert sig.sl_est == pytest.approx(sig.entry_est - 2 * sig.atr)
    assert {"ema_fast", "ema_slow", "atr", "dc_high", "dc_low"} <= set(sig.indicators) and sig.reason
    # condition 5: an open position blocks the signal
    assert A.generate_signal(ind, 29, state(open=True), P_A) is None


def test_a_no_long_without_breakout_or_trend():
    # rising trend but the last close does not exceed the previous 4 highs
    c = list(np.linspace(100, 110, 29)) + [109.0]
    assert A.generate_signal(_a_ind(c), 29, state(), P_A) is None
    # breakout above the channel but EMA fast < EMA slow (downtrend) -> no long
    c = list(np.linspace(120, 100, 29)) + [100.6]
    s = A.generate_signal(_a_ind(c), 29, state(), P_A)
    assert s is None or s.direction == -1


def test_a_short_mirror():
    sig = A.generate_signal(_a_ind(list(np.linspace(110, 100, 29)) + [98.0]), 29, state(), P_A)
    assert sig is not None and sig.direction == -1 and sig.sl_est == pytest.approx(sig.entry_est + 2 * sig.atr)


def test_a_trailing_only_tightens_and_uses_current_atr():
    sig = C.Signal("X", 0, "donchian", 1, 100, 98, None, 1.0, {}, "", 0)
    pos = C.Position(sig, 1, 100, 98, None, 0, 0, 2, 105, 99)
    ind = {"atr": np.array([1.0, 1.0, 3.0])}
    A.manage_open_position(pos, ind, 1, P_A, "close")
    assert pos.sl == pytest.approx(105 - 2 * 1.0)
    A.manage_open_position(pos, ind, 2, P_A, "close")  # wider ATR would loosen -> keep 103
    assert pos.sl == pytest.approx(103)
    short = C.Position(sig, -1, 100, 102, None, 0, 0, 2, 101, 95)
    A.manage_open_position(short, ind, 1, P_A, "close")
    assert short.sl == pytest.approx(97)


def test_a_entry_next_open_and_initial_sl_from_signal_atr():
    c = list(np.linspace(100, 110, 29)) + [112.0, 112.5, 113]
    df = bars(np.r_[c[:30], [112.2, 112.6]], np.array(c) + 0.5, np.array(c) - 0.5, c)
    res = A.backtest(df, "EURUSD", P_A, CFG)
    t = res["trades"][0]
    sig = next(s for s in res["signals"] if s.status == "filled")
    assert t["entry"] == df["open"].iloc[sig.bar + 1]
    assert t["sl_initial"] == pytest.approx(t["entry"] - 2 * sig.atr)
    assert t["tp"] is None


# ------------------------------------------------------------------ B: ORB
P_B = dict(CFG["orb"], or_minutes=30, atr_period=3, vol_sma=3)


def orb_day(after_close: list[float], vol=None, start="2024-03-05 14:30"):
    """US500 session 09:30 NY = 14:30 UTC (EST, before DST): 6 OR bars of range 99..101, then `after_close`."""
    orc = [100.0] * 6
    c = np.array(orc + after_close)
    h = np.r_[[101.0] * 6, np.array(after_close) + 0.2]
    low = np.r_[[99.0] * 6, np.array(after_close) - 0.2]
    o = np.r_[[100.0] * 6, [100.0] + after_close[:-1]]
    return bars(o, h, low, c, start=start, minutes=5, vol=vol)


def _b(df, p=P_B):
    return C.to_arrays(B.calculate_indicators(df, p, CFG, "US500"))


def test_b_opening_range_session_timezone_and_dst():
    ind = _b(orb_day([100.5, 101.5, 101.6]))
    assert np.isnan(ind["or_high"][:6]).all() and ind["or_high"][6] == 101 and ind["or_low"][6] == 99
    # after the US DST switch (10 March 2024) the session opens at 13:30 UTC
    ind2 = _b(orb_day([100.5, 101.5], start="2024-03-12 13:30"))
    assert ind2["or_high"][6] == 101


def test_b_long_breakout_cross_and_stop_target():
    df = orb_day([100.5, 101.5, 101.6])
    ind = _b(df)
    sig = B.generate_signal(ind, 7, state(instrument="US500"), P_B)
    assert sig is not None and sig.direction == 1 and sig.sl_est == 99
    assert B.generate_signal(ind, 8, state(instrument="US500"), P_B) is None  # previous close already above
    sl, tp = B.on_fill(sig, 101.4, ind, 8, P_B)
    assert sl == 99 and tp == pytest.approx(101.4 + 2 * (101.4 - 99))


def test_b_skip_when_sl_wider_than_two_atr_and_one_trade_per_day():
    df = orb_day([100.5, 101.5, 101.6])
    ind = _b(df)
    sig = B.generate_signal(ind, 7, state(instrument="US500"), P_B)
    assert B.on_fill(sig, 101.4, ind, 8, dict(P_B, max_sl_atr=0.1)) == "SL > 2×ATR"
    st = state(instrument="US500", day_trades={int(ind["sid"][7]): 1})
    assert B.generate_signal(ind, 7, st, P_B) is None


def test_b_volume_filter_only_where_volume_exists():
    vol = [10.0] * 7 + [1.0, 1.0]
    ind = _b(orb_day([100.5, 101.5, 101.6], vol=vol))
    assert ind["use_volume"][0] == 1.0 and B.generate_signal(ind, 7, state(instrument="US500"), P_B) is None
    ind_nov = _b(orb_day([100.5, 101.5, 101.6]))
    assert ind_nov["use_volume"][0] == 0.0 and B.generate_signal(ind_nov, 7, state(instrument="US500"), P_B) is not None


def test_b_incomplete_opening_range_skips_day_and_session_end_exit():
    df = orb_day([100.5, 101.5]).drop(index=pd.Timestamp("2024-03-05 14:35", tz="UTC"))
    assert np.isnan(_b(df)["or_high"]).all()
    sig = C.Signal("US500", 0, "orb", 1, 101, 99, 105, 1, {"sid": 0}, "", 0)
    pos = C.Position(sig, 1, 101, 99, 105, 0, 0, 2, 101, 101, extra={"sid": 5})
    ind = {
        "sid": np.array([5, 5]),
        "close_time_s": np.array([100, 200]),
        "s_end": np.array([200, 200]),
        "close": np.array([1.0, 2.0]),
        "open": np.array([1.0, 2.0]),
    }
    assert B.manage_open_position(pos, ind, 0, P_B, "close") is None
    assert B.manage_open_position(pos, ind, 1, P_B, "close").reason == "kraj sesije"


# ------------------------------------------------------------------ C: intraday momentum
P_C = dict(CFG["momentum"], atr_period=3, vol_sma=3, lookback=4)


def mom_day(closes, start="2024-03-05 14:30", vol=None):
    c = np.array(closes, dtype=float)
    o = np.r_[[c[0]], c[:-1]]
    return bars(o, np.maximum(o, c) + 0.05, np.minimum(o, c) - 0.05, c, start=start, minutes=15, vol=vol)


def _c(df, p=P_C):
    return C.to_arrays(M.calculate_indicators(df, p, CFG, "US500"))


def test_c_session_return_and_long_rule():
    df = mom_day([100, 100.05, 100.1, 100.1, 100.12, 100.5])
    ind = _c(df)
    assert ind["session_open"][5] == 100 and ind["session_return"][5] == pytest.approx(0.005)
    sig = M.generate_signal(ind, 5, state(instrument="US500"), P_C)
    assert sig is not None and sig.direction == 1
    sl, tp = M.on_fill(sig, 100.5, ind, 5, P_C)
    assert sl == pytest.approx(100.5 - 1.5 * sig.atr) and tp == pytest.approx(100.5 + 2 * 1.5 * sig.atr)


def test_c_threshold_and_breakout_both_needed():
    ind = _c(mom_day([100, 100.05, 100.1, 100.1, 100.12, 100.15]))  # breakout but return 0.15 % < 0.2 %
    assert M.generate_signal(ind, 5, state(instrument="US500"), P_C) is None
    ind = _c(mom_day([100, 101, 101.5, 101.6, 101.7, 101.0]))  # return > 0.2 % but no new 4-bar high
    assert M.generate_signal(ind, 5, state(instrument="US500"), P_C) is None


def test_c_short_and_no_entry_last_30_minutes():
    ind = _c(mom_day([100, 99.95, 99.9, 99.9, 99.88, 99.5]))
    assert M.generate_signal(ind, 5, state(instrument="US500"), P_C).direction == -1
    # session ends 16:00 NY = 21:00 UTC; a bar closing at 20:30 UTC is inside the last 30 minutes
    late = _c(mom_day([100, 100.05, 100.1, 100.1, 100.12, 100.5], start="2024-03-05 19:15"))
    assert np.isnan(late["session_open"]).all() or M.generate_signal(late, 5, state(instrument="US500"), P_C) is None


# ------------------------------------------------------------------ D: mean reversion
P_D = dict(CFG["meanrev"], rsi_period=3, adx_period=3, atr_period=3)  # BB(20, 2) as specified


def test_d_long_rule_and_fixed_middle_tp():
    c = np.r_[100 + 0.1 * np.sin(np.arange(30)), [98.0]]
    ind = C.to_arrays(D.calculate_indicators(bars(c, c + 0.3, c - 0.3, c, minutes=15), P_D, CFG))
    assert c[30] < ind["bb_low"][30] and ind["rsi"][30] < 30
    ind["adx"][:] = 10.0  # isolate the band/RSI rule
    sig = D.generate_signal(ind, 30, state(), P_D)
    assert sig is not None and sig.direction == 1 and sig.tp_est == pytest.approx(ind["bb_mid"][30])
    assert D.generate_signal(ind, 29, state(), P_D) is None  # inside the bands
    ind["adx"][:] = 20.0
    assert D.generate_signal(ind, 30, state(), P_D) is None  # ADX >= 20 blocks


def test_d_skip_rules_and_time_exit():
    sig = C.Signal("EURUSD", 0, "meanrev", 1, 1.0950, 1.0935, 1.1000, 0.001, {}, "", 0)
    assert D.on_fill(sig, 1.1001, {}, 0, P_D) == "TP već dosegnut"
    assert D.on_fill(sig, 1.09985, {}, 0, P_D) == "TP bliže od troška"  # 1.5 pip room < 1.8 pip cost
    sl, tp = D.on_fill(sig, 1.0950, {}, 0, P_D)
    assert sl == pytest.approx(1.0950 - 1.5 * 0.001) and tp == 1.1000
    pos = C.Position(sig, 1, 1.095, sl, tp, 10, 0, 0.0015, 1.095, 1.095)
    ind = {"open": np.full(50, 1.096)}
    assert D.manage_open_position(pos, ind, 41, P_D, "open") is None
    ex = D.manage_open_position(pos, ind, 42, P_D, "open")
    assert ex is not None and ex.at == "open" and "32" in ex.reason


# ------------------------------------------------------------------ engine records, regime filter, no look-ahead
def test_trade_record_fields_costs_and_r():
    c = list(np.linspace(100, 110, 29)) + [112.0, 112.5, 90]
    df = bars(np.r_[c[:30], [112.2, 105]], np.array(c) + 0.5, np.array(c) - 0.5, c)
    t = A.backtest(df, "EURUSD", P_A, CFG)["trades"][0]
    for k in (
        "entry",
        "exit",
        "gross_pnl_price",
        "net_pnl_price",
        "cost_price",
        "duration_min",
        "mfe_r",
        "mae_r",
        "exit_reason",
        "atr",
        "indicators",
        "reason",
    ):
        assert k in t
    assert t["net_pnl_price"] == pytest.approx(t["gross_pnl_price"] - C.cost_price("EURUSD", t["entry"]))
    assert t["net_r"] == pytest.approx(t["net_pnl_price"] / t["risk_price"]) and t["mae_r"] >= 0


def test_regime_filter_blocks_signal():
    cfg = copy.deepcopy(CFG)
    up = list(np.linspace(100, 110, 29)) + [112.0, 112.5]
    df = bars(up, np.array(up) + 0.5, np.array(up) - 0.5, up)
    res = A.backtest(
        df,
        "EURUSD",
        dict(P_A, regime_filter=True),
        dict(cfg, regime=dict(cfg["regime"], allowed={"donchian": ["ranging"]})),
    )
    assert res["trades"] == [] and all(s.status == "skipped:režim" for s in res["signals"])


def test_no_lookahead_signals_identical_on_truncated_data():
    rng = np.random.default_rng(7)
    c = 100 + np.cumsum(rng.normal(0, 1, 400))
    df = bars(c, c + 1, c - 1, c)
    full = A.backtest(df, "EURUSD", P_A, CFG)["signals"]
    part = A.backtest(df.iloc[:250], "EURUSD", P_A, CFG)["signals"]
    assert [(s.bar, s.direction) for s in full if s.bar < 249] == [(s.bar, s.direction) for s in part if s.bar < 249]


# ------------------------------------------------------------------ E: cross-sectional momentum (code only)
P_E = dict(CFG["xsec"], min_universe=5, lookbacks=[2, 3, 4], skip_days=1, quantile=0.2)


def test_e_score_skips_last_days_and_ranks_top_quintile():
    idx = pd.bdate_range("2024-01-01", periods=10)
    closes = pd.DataFrame({f"S{k}": 100 * (1 + 0.01 * k) ** np.arange(10) for k in range(10)}, index=idx)
    closes.iloc[-1, 0] = 10_000  # a jump on the last day is ignored (skip 1 day)
    sc = E.calculate_indicators(closes, P_E)
    row = sc.iloc[-1]
    assert row["S9"] > row["S1"] and np.isfinite(row["S0"]) and row["S0"] < row["S9"]
    sel = E.generate_signal(row, pd.Series(True, index=closes.columns), P_E)
    assert sel["long"] == ["S9", "S8"] and sel["short"] == []


def test_e_universe_too_small_and_exit_reasons_and_size():
    row = pd.Series({"A": 1.0, "B": 0.5})
    assert E.generate_signal(row, pd.Series(True, index=row.index), P_E)["long"] == []
    ex = E.manage_open_position(
        {"A": 1, "B": 1, "C": 1}, {"long": ["A"], "short": []}, pd.Series({"A": True, "B": True, "C": False})
    )
    assert ex == {"B": "izašao iz kvintila", "C": "izašao iz univerzuma"}
    assert E.calculate_position_size(10_000, 4, 50.0, 1, 1) == 50


# ------------------------------------------------------------------ portfolio priority
def test_portfolio_checks_in_order():
    lim = CFG["portfolio"]
    open_pos = [{"strategy": "donchian", "instrument": "EURUSD", "direction": 1, "risk_pct": 1.0}]
    o1 = {"strategy": "donchian", "instrument": "EURUSD", "direction": 1, "risk_pct": 1.0}
    ok, why = P.check_new_order(o1, open_pos, {}, [], lim)
    assert not ok and why[0].startswith("1:")
    o2 = {"strategy": "orb", "instrument": "GBPUSD", "direction": 1, "risk_pct": 1.0}
    ok, why = P.check_new_order(o2, open_pos, {("EURUSD", "GBPUSD"): 0.9}, [], lim)
    assert not ok and why[0].startswith("2:")
    ok, why = P.check_new_order(dict(o2, risk_pct=4.5), open_pos, {}, [], lim)
    assert not ok and why[0].startswith("3:")
    dup = dict(o2, strategy="momentum")
    ok, why = P.check_new_order(o2, open_pos, {}, [o2, dup], lim)
    assert not ok and why[0].startswith("4:")
    assert P.check_new_order(o2, open_pos, {}, [o2], lim) == (True, [])
