import pytest

from app.services import sizing as S


def test_risk_fraction_rules():
    assert S.risk_fraction(False, False) == 0.01
    assert S.risk_fraction(True, False) == 0.005
    assert S.risk_fraction(False, True) == 0.005
    assert S.risk_fraction(True, True) == 0.005


def test_pip_sizes():
    assert S.pip_size("EURUSD", "fx") == 0.0001
    assert S.pip_size("USDJPY", "fx") == 0.01
    assert S.pip_size("XAUUSD", "metal") == 0.1
    assert S.pip_size("AAPL", "stock") is None


def test_eurusd_lot_in_usd_account():
    # 10 000 USD, 1 % = 100 USD, 40 pip stop on EURUSD: pip value 10 USD/lot -> 0.25 lot
    p = S.position_size(10_000, 0.01, 1.0850, 1.0810, "EURUSD", "fx", target=1.0978, account_ccy="USD")
    assert p.risk_amount == 100.0
    assert p.stop_pips == pytest.approx(40.0)
    assert p.size == 0.25 and p.size_unit == "lot"
    assert p.actual_risk_amount == pytest.approx(100.0, abs=0.01)
    assert p.rr == pytest.approx(3.2, abs=0.01)


def test_eurusd_lot_in_eur_account_and_rounding_down():
    # 10 000 EUR, 0.5 % = 50 EUR; 40 pips = 0.004 USD/unit = 0.004/1.085 EUR/unit -> 0.1356 lot -> floor 0.13
    p = S.position_size(10_000, 0.005, 1.0850, 1.0810, "EURUSD", "fx", account_ccy="EUR", eurusd=1.085)
    assert p.risk_amount == 50.0
    assert p.size == 0.13
    assert p.actual_risk_amount <= p.risk_amount


def test_short_trade_rr_and_gold_lots():
    p = S.position_size(20_000, 0.01, 2358.0, 2368.0, "XAUUSD", "metal", target=2328.0, account_ccy="USD")
    # 10 USD/oz stop, lot = 100 oz -> 1000 USD/lot; 200 USD risk -> 0.2 lot
    assert p.stop_pips == pytest.approx(100.0)
    assert p.size == 0.2
    assert p.rr == pytest.approx(3.0)


def test_stock_units_and_target_on_wrong_side():
    p = S.position_size(10_000, 0.01, 100.0, 95.0, "AAPL", "stock", target=90.0, account_ccy="USD")
    assert p.size == 20.0 and p.size_unit == "kom"
    assert p.rr is None  # target below a long entry is not a reward


def test_missing_fx_rate_is_reported_not_guessed():
    p = S.position_size(10_000, 0.01, 1.0850, 1.0810, "EURUSD", "fx", account_ccy="EUR", eurusd=None)
    assert p.size is None and "nema tečaja" in p.message


def test_invalid_inputs():
    with pytest.raises(ValueError):
        S.position_size(10_000, 0.01, 1.08, 1.08, "EURUSD", "fx", account_ccy="USD")
    with pytest.raises(ValueError):
        S.position_size(0, 0.01, 1.08, 1.07, "EURUSD", "fx", account_ccy="USD")


def test_too_wide_stop_gives_zero():
    p = S.position_size(100, 0.01, 1.0850, 1.0350, "EURUSD", "fx", account_ccy="USD")
    assert p.size == 0 and p.message


def test_daily_and_weekly_limits():
    assert S.daily_guard(0.0, 0.0, 0).allowed
    assert S.daily_guard(0.01, 0.01, 0).allowed  # 1 % + 1 % = 2 % is exactly the limit
    g = S.daily_guard(0.015, 0.015, 0)
    assert not g.allowed and "dnevni" in g.reason
    assert S.daily_guard(0.015, 0.015, 0, next_risk=0.005).allowed
    w = S.daily_guard(0.0, 0.045, 0)
    assert not w.allowed and "tjedni" in w.reason


def test_pause_after_three_losses():
    assert S.consecutive_losses([1.0, -1.0, -1.0, -1.0]) == 3
    assert S.consecutive_losses([-1.0, 2.0, -1.0]) == 1
    assert S.consecutive_losses([]) == 0
    g = S.daily_guard(0.0, 0.0, 3)
    assert not g.allowed and "pauza" in g.reason


def test_index_cfd_and_silver():
    p = S.position_size(10_000, 0.01, 6000.0, 5980.0, "US500", "index", target=6060.0, account_ccy="USD")
    assert p.stop_pips == 20.0 and p.size == 5.0 and p.size_unit.startswith("ugovora")
    assert p.rr == 3.0
    eu = S.position_size(10_000, 0.01, 20000.0, 19950.0, "DE40", "index", account_ccy="EUR")
    assert eu.size == 2.0  # EUR-quoted index in an EUR account: no conversion
    ag = S.position_size(10_000, 0.01, 30.0, 29.5, "XAGUSD", "metal", account_ccy="USD")
    assert ag.stop_pips == 50.0 and ag.size == 0.04  # 0.5 $/oz × 5000 oz = 2500 $/lot → 100/2500
