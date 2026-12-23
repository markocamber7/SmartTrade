from datetime import UTC, datetime, timedelta

import pytest

from app.services import timemachine as TM
from app.services.providers.base import CandleDTO


def _flat(days: int = 5, step: float = 0.0) -> list[CandleDTO]:
    out = []
    t0 = datetime(2026, 1, 5, 14, 30, tzinfo=UTC)
    p = 100.0
    for d in range(days):
        for i in range(78):
            t = t0 + timedelta(days=d, minutes=5 * i)
            o = p
            p = p * (1 + step)
            out.append(CandleDTO(t, o, max(o, p) * 1.001, min(o, p) * 0.999, p, 0))
    return out


def test_deterministic_and_probabilities_sum_to_one():
    c = _flat()
    a = TM.simulate(c, 1, 100.0, 99.0, 102.0, bars=30, n=500)
    b = TM.simulate(c, 1, 100.0, 99.0, 102.0, bars=30, n=500)
    assert a["p_target"] == b["p_target"] and a["p_stop"] == b["p_stop"]
    assert a["p_target"] + a["p_stop"] + a["p_open"] == pytest.approx(1.0)
    assert a["breakeven"] == pytest.approx(1 / 3)


def test_trending_up_hits_target_short_hits_stop():
    c = _flat(step=0.002)  # every bar +0.2 %
    long = TM.simulate(c, 1, 100.0, 99.0, 101.0, bars=20, n=200)
    assert long["p_target"] == 1.0
    short = TM.simulate(c, -1, 100.0, 101.0, 99.0, bars=20, n=200)
    assert short["p_stop"] == 1.0


def test_stop_checked_before_target_in_same_bar():
    t0 = datetime(2026, 1, 5, 14, 30, tzinfo=UTC)
    c = [CandleDTO(t0 + timedelta(minutes=5 * i), 100, 103, 97, 100, 0) for i in range(100)]  # wide bars
    r = TM.simulate(c, 1, 100.0, 99.0, 101.0, bars=5, n=50)
    assert r["p_stop"] == 1.0


def test_flat_market_stays_open():
    t0 = datetime(2026, 1, 5, 14, 30, tzinfo=UTC)
    c = [CandleDTO(t0 + timedelta(minutes=5 * i), 100, 100.01, 99.99, 100, 0) for i in range(200)]
    r = TM.simulate(c, 1, 100.0, 99.0, 101.0, bars=10, n=50)
    assert r["p_open"] == 1.0 and r["target_share_decided"] is None


def test_invalid_levels():
    c = _flat()
    with pytest.raises(ValueError):
        TM.simulate(c, 1, 100.0, 101.0, 102.0)
    with pytest.raises(ValueError):
        TM.simulate(c, -1, 100.0, 101.0, 102.0)


def test_pool_skips_overnight_gaps():
    c = _flat(days=2)
    pool = TM.build_pool(c, 5)
    assert sum(len(v) for v in pool.values()) == 2 * 78 - 2  # one gap between sessions + first bar
