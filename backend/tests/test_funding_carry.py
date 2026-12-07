from datetime import UTC, datetime, timedelta

import pandas as pd


def _hist(rate: float, end: datetime, days: int = 10) -> list[dict]:
    t0 = end - timedelta(days=days)
    hours = pd.date_range(t0, end, freq="1h", inclusive="left")
    return [{"timestamp": int(h.timestamp() * 1000), "interest_1h": rate, "index_price": 100.0} for h in hours]


def test_carry_opens_accrues_and_closes(monkeypatch, tmp_path):
    from app.services import funding_carry as fc

    monkeypatch.setattr(fc, "out_dir", lambda: tmp_path)
    rate = {"v": 0.20 / 365 / 24}  # 20 % a year → above the 10 % entry
    now = {"t": datetime(2026, 12, 1, 0, 19, tzinfo=UTC)}

    def get(method, params):
        if method == "get_funding_rate_history":
            return _hist(rate["v"], now["t"])
        return {"mark_price": 100.0, "index_price": 100.0}

    st, msgs = fc.run(now["t"], get)
    assert {m[1] for m in msgs} == {"Carry BTC: OTVORI", "Carry ETH: OTVORI"}
    assert st["coins"]["BTC"]["on"] and abs(st["coins"]["BTC"]["apy7"] - 0.20) < 1e-9

    now["t"] += timedelta(days=1)
    st, msgs = fc.run(now["t"], get)
    assert msgs == []  # nothing new to push while the carry is held
    btc = st["coins"]["BTC"]
    assert abs(btc["funding"] - 0.20 / 365) < 1e-6  # one more day of funding accrued
    assert abs(btc["pnl"] - (btc["funding"] - fc.COST_SIDE)) < 1e-9  # flat prices: funding minus opening cost

    rate["v"] = -0.05 / 365 / 24  # funding turns negative → close
    now["t"] += timedelta(days=1)
    st, msgs = fc.run(now["t"], get)
    assert {m[1] for m in msgs} == {"Carry BTC: ZATVORI", "Carry ETH: ZATVORI"}
    assert not st["coins"]["BTC"]["on"] and len(st["closed"]) == 2
    v = fc.view()
    assert v["paper"]["n"] == 2 and "nije financijski savjet" in v["disclaimer"]


def test_carry_stays_out_when_funding_low(monkeypatch, tmp_path):
    from app.services import funding_carry as fc

    monkeypatch.setattr(fc, "out_dir", lambda: tmp_path)
    now = datetime(2026, 12, 1, 0, 19, tzinfo=UTC)

    def get(method, params):
        if method == "get_funding_rate_history":
            return _hist(0.05 / 365 / 24, now)
        return {"mark_price": 100.0, "index_price": 100.0}

    st, msgs = fc.run(now, get)
    assert msgs == [] and not st["coins"]["BTC"]["on"]
