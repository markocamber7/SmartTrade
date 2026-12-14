"""Quarterly Theory bot: cycle boundaries in New York time, Q2 manipulation reading, signal, paper outcome, API."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services import qt_bot as QT


def test_day_cycle_quarters_in_new_york_time():
    t = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)  # 04:00 NY (winter, UTC-5) → London quarter
    start, b, q = QT.quarters("day", t)
    assert start == datetime(2026, 12, 6, 23, 0, tzinfo=UTC)  # 18:00 NY
    assert b[1] == datetime(2026, 12, 7, 5, 0, tzinfo=UTC)  # true open = 00:00 NY
    assert q == 2
    _, _, q_summer = QT.quarters("day", datetime(2026, 7, 7, 9, 0, tzinfo=UTC))  # 05:00 NY (UTC-4)
    assert q_summer == 2


def test_week_month_year_session():
    wed = datetime(2026, 12, 9, 15, 0, tzinfo=UTC)  # Wednesday 10:00 NY
    s, b, q = QT.quarters("week", wed)
    assert s == datetime(2026, 12, 6, 23, 0, tzinfo=UTC) and q == 3  # opened Sunday 18:00 NY
    _, _, qm = QT.quarters("month", datetime(2026, 12, 16, 12, tzinfo=UTC))
    _, by, qy = QT.quarters("year", datetime(2026, 5, 1, 12, tzinfo=UTC))
    assert qm == 3 and qy == 2 and by[1].month == 4
    _, bs, qs = QT.quarters("session", datetime(2026, 12, 7, 6, 40, tzinfo=UTC))  # 01:40 NY, London from 00:00
    assert qs == 2 and bs[0] == datetime(2026, 12, 7, 5, 0, tzinfo=UTC)


def day_bars(q2_low: float, last: float) -> list:
    """Asia 1.1000-1.1100, London dips to q2_low then the last close is `last`."""
    t0 = datetime(2026, 12, 6, 23, 0, tzinfo=UTC)
    out = []
    for i in range(24):  # Asia, 15 min bars
        t = t0 + timedelta(minutes=15 * i)
        out.append((t, 1.1020, 1.1100, 1.1000, 1.1020))
    t1 = t0 + timedelta(hours=6)
    out.append((t1, 1.1020, 1.1025, q2_low, 1.1005))  # true open 1.1020
    out.append((t1 + timedelta(minutes=15), 1.1005, max(last, 1.1010), 1.1004, last))
    return out


def test_manipulation_down_then_back_above_true_open_is_bullish():
    now = datetime(2026, 12, 7, 5, 31, tzinfo=UTC)
    c = QT.read_cycle(day_bars(1.0990, 1.1030), "day", now)
    assert c["quarter"] == 2 and c["bias"] == 1 and "PREMA GORE" in c["expect"]
    sig = QT.signal(day_bars(1.0990, 1.1030), now)
    assert sig and sig["dir"] == 1 and sig["stop"] == 1.0990 and sig["target"] == 1.1100
    still_below = QT.read_cycle(day_bars(1.0990, 1.1010), "day", now)
    assert still_below["bias"] == 0 and "nije potvrđena" in still_below["expect"]


def test_no_manipulation_no_signal():
    now = datetime(2026, 12, 7, 5, 31, tzinfo=UTC)
    assert QT.signal(day_bars(1.1001, 1.1030), now) is None


def test_resolve_stop_first():
    t = datetime(2026, 12, 7, 6, 0, tzinfo=UTC)
    sig = {"at": t.isoformat(), "dir": 1, "entry": 1.1030, "stop": 1.0990, "target": 1.1050, "rr": 0.5}
    QT.resolve(sig, [(t + timedelta(minutes=15), 1.1030, 1.1060, 1.0980, 1.1000)])
    assert sig["result_r"] == -1.0 and sig["exit"] == "SL"


def test_api(client):
    r = client.get("/api/qt")
    assert r.status_code == 200
    j = r.json()
    assert "nije prošao" in j["backtest_note"] and isinstance(j["states"], list)


def test_api_any_searched_element(client):
    r = client.get("/api/qt/market/audusd")
    assert r.status_code == 200
    j = r.json()
    assert j["symbol"] == "AUDUSD" and j["tracked"] is False and "cycles" in j
    assert client.get("/api/qt/market/EURUSD").json()["tracked"] is True
    assert client.get("/api/qt/market/NEPOSTOJI").status_code == 404
