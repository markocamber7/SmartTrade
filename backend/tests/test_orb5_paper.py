"""Round 84 follow-up: US100 5-min ORB paper tracking — same trades as the lab rule, live states, push messages."""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.services import orb5_paper as O


def day(date: str, path: list[float], start: str = "09:30") -> pd.DataFrame:
    """M1 bars (UTC index) whose closes follow `path` from `start` NY; high/low ±1 around open/close."""
    t0 = pd.Timestamp(f"{date} {start}", tz=O.NY)
    idx = pd.date_range(t0, periods=len(path), freq="1min")
    c = np.array(path, float)
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame(
        {"open": o, "high": np.maximum(o, c) + 1, "low": np.minimum(o, c) - 1, "close": c}, index=idx.tz_convert("UTC")
    )


def session(after: list[float]) -> list[float]:
    rng = [100.0, 101.0, 99.0, 100.0, 100.0]  # 09:30-09:34: range high 102, low 98 (with ±1 wicks)
    path = rng + after
    return path + [path[-1]] * (390 - len(path))


AFTER_CLOSE = datetime(2027, 1, 5, 22, 0, tzinfo=UTC)


def test_long_breakout_held_to_close():
    m1 = day("2027-01-04", session([100.0, 101.5, 104.0, 110.0, 120.0]))
    d = O.track(m1, AFTER_CLOSE, forward_start="2027-01-01")["days"][0]
    assert d["state"] == "zatvoren" and d["side"] == 1
    assert d["entry"] == 102.0 and d["stop"] == 98.0  # range edge / other side
    assert d["exit_reason"] == "15:59" and d["exit"] == 120.0
    assert np.isclose(d["r"], (18.0 - O.cost()) / 4.0)


def test_short_stopped_out():
    m1 = day("2027-01-04", session([100.0, 98.5, 96.0, 100.0, 104.0]))
    d = O.track(m1, AFTER_CLOSE, forward_start="2027-01-01")["days"][0]
    assert d["side"] == -1 and d["exit_reason"] == "stop" and d["exit"] == 102.0
    assert d["r"] < -1


def test_live_open_state_and_forward_start():
    m1 = day("2027-01-04", session([100.0, 101.5, 104.0])[:20])
    now = datetime(2027, 1, 4, 15, 0, tzinfo=UTC)  # 10:00 NY
    d = O.track(m1, now, forward_start="2027-01-01")["days"][0]
    assert d["state"] == "otvoren" and d["open_r"] > 0
    assert O.track(m1, now, forward_start="2027-02-01")["days"] == []


def test_matches_lab_rule():
    from lab.vp84 import orb_trades

    rng = np.random.default_rng(3)
    parts = []
    for d in pd.bdate_range("2027-01-04", periods=15):
        walk = list(100 + np.cumsum(rng.normal(0, 0.8, 390)))
        parts.append(day(str(d.date()), walk))
    m1 = pd.concat(parts)
    lab = orb_trades(m1, O.cost(), "US100")
    lab = lab[lab.rule == "orb5"]
    live = [d for d in O.track(m1, datetime(2027, 2, 1, tzinfo=UTC), "2027-01-01")["days"] if d["state"] == "zatvoren"]
    assert len(live) == len(lab) > 0
    assert np.allclose(sorted(d["r"] for d in live), sorted(lab.r))


def test_messages_and_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(O, "out_dir", lambda: tmp_path)
    m1 = day("2027-01-04", session([100.0, 101.5, 104.0, 110.0]))
    data = O.run(now=AFTER_CLOSE, m1=m1)
    keys = [k for k, _, _ in O.messages(data)]
    assert "orb5:in:2027-01-04" in keys and "orb5:close:2027-01-04" in keys
    assert data["summary"]["state"] == "premalo" and data["summary"]["n"] == 1
    assert "NEPOTVRĐENO" in O.messages(data)[0][1]
    assert O.view()["status"] == "čeka"
