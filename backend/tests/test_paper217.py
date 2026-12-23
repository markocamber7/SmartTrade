"""Round 217 paper portfolio: IBS / TT / weekend gap rules on synthetic H1 bars (no network)."""

from __future__ import annotations

import pandas as pd

from app.services import paper217 as P

START = pd.Timestamp("2026-12-13 22:00", tz="UTC")  # Sunday 17:00 NY (EST) = first bar of the Monday daily bar
NEUTRAL = (100.0, 102.0, 98.0, 100.0)  # IBS 0.5; the first bar has no previous day, so it never signals


def make_h1(days: list[tuple[float, float, float, float]], start: pd.Timestamp = START) -> pd.DataFrame:
    """One NY trading day = 24 H1 bars from 17:00 NY; Friday -> Sunday is skipped (weekend gap)."""
    rows, t = [], start
    for k, (o, h, lo, c) in enumerate(days):
        if k and t.tz_convert("America/New_York").weekday() == 4:  # Friday 17:00 NY -> Sunday 17:00 NY
            t += pd.Timedelta(hours=48)
        mid = (h + lo) / 2
        for j in range(24):
            op = o if j == 0 else mid
            cl = c if j == 23 else mid
            rows.append((t, op, h if j == 5 else max(op, cl), lo if j == 10 else min(op, cl), cl))
            t += pd.Timedelta(hours=1)
    return pd.DataFrame(rows, columns=["t", "open", "high", "low", "close"]).set_index("t")


def test_ibs_signal_enters_next_open_and_exits_that_close():
    # Tuesday closes near its low (IBS 0.1) -> Wednesday open 101 -> Wednesday close 102
    h1 = make_h1([NEUTRAL, (100, 105, 95, 96), (101, 103, 99, 102), (102, 104, 100, 103)])
    d = P.daily(h1)
    now = h1.index[-1] + pd.Timedelta(hours=1)
    t = [x for x in P.index_trades(d, "IBS", now, start=START) if x["signal_day"] == "2026-12-15"]
    assert t and t[0]["ibs"] == 0.1 and t[0]["state"] == "zatvoren"
    assert t[0]["entry"] == 101 and t[0]["exit"] == 102
    assert abs(t[0]["net_pct"] - ((102 / 101 - 1 - P.COST_IDX - P.SWAP) * 100)) < 1e-3


def test_ibs_pending_when_next_day_not_started():
    h1 = make_h1([NEUTRAL, (100, 105, 95, 96)])
    d = P.daily(h1)
    t = P.index_trades(d, "IBS", h1.index[-1] + pd.Timedelta(hours=1), start=START)
    assert t[0]["state"] == "signal" and "entry" not in t[0]


def test_tt_needs_monday_below_friday():
    # Mon..Fri, then Mon below Fri -> Tuesday trade; IBS-neutral bars (close mid-range)
    days = [(100, 102, 98, 100)] * 5 + [(100, 101, 97, 99), (99, 101, 97, 100)]
    h1 = make_h1(days)
    d = P.daily(h1)
    tt = P.index_trades(d, "TT", h1.index[-1] + pd.Timedelta(hours=1), start=START)
    assert [x["signal_day"] for x in tt] == ["2026-12-21"]
    assert tt[0]["entry_day"] == "2026-12-22" and tt[0]["state"] == "zatvoren"


def test_weekend_gap_fill_hits_tp():
    days = [(1.10, 1.102, 1.098, 1.10)] * 20
    h1 = make_h1(days, start=pd.Timestamp("2026-11-15 22:00", tz="UTC"))
    # make the week open 0.003 above Friday's close, then trade back down to it
    i = int((h1.index[1:] - h1.index[:-1] >= pd.Timedelta(hours=40)).nonzero()[0][-1]) + 1
    h1.iloc[i, h1.columns.get_loc("open")] = 1.103
    h1.iloc[i, h1.columns.get_loc("high")] = 1.103
    g = [
        x
        for x in P.gap_trades(h1, start=pd.Timestamp("2026-11-01", tz="UTC"))
        if x["week"] == str(h1.index[i].tz_convert("America/New_York").date())
    ]
    assert g and g[0]["side"] == -1 and g[0]["state"] == "zatvoren" and g[0]["exit_reason"] == "TP"
    assert abs(g[0]["tp"] - 1.10) < 1e-9 and abs(g[0]["sl"] - 1.106) < 1e-9
    assert 0.8 < g[0]["r"] < 1.0  # +1 R minus cost


def test_gap_plan_only_on_weekend():
    days = [(1.10, 1.102, 1.098, 1.10)] * 20
    h1 = make_h1(days, start=pd.Timestamp("2026-11-15 22:00", tz="UTC"))
    end = h1.index[-1] + pd.Timedelta(hours=1)
    sat = end + pd.Timedelta(hours=20)
    assert end.tz_convert("America/New_York").weekday() == 4
    p = P.gap_plan(h1, sat)
    assert p and p["short_above"] > p["friday_close"] > p["long_below"]
    assert P.gap_plan(h1, end - pd.Timedelta(hours=30)) is None


def test_run_marks_missing_data_and_builds_messages(tmp_path, monkeypatch):
    monkeypatch.setattr(P, "_file", lambda: tmp_path / "p217.json")
    monkeypatch.setattr(P, "FORWARD_START", START)
    h1 = make_h1([NEUTRAL, (100, 105, 95, 96), (101, 103, 99, 102), (102, 104, 100, 103)])
    now = (h1.index[-1] + pd.Timedelta(hours=1)).to_pydatetime()
    data = P.run(None, now=now, frames={"US500": h1})
    by = {m["symbol"]: m for m in data["markets"]}
    assert by["US500"]["status"] == "ok" and by["EURUSD"]["status"] == "nema podataka"
    assert data["portfolio"]["per"]["IBS"]["n"] >= 1 and data["summary"]["state"] == "premalo"
    keys = [k for k, _, _ in P.messages(data)]
    assert "p217:IBS:2026-12-15:US500:out" in keys and len(keys) == len(set(keys))


def test_verdict_rules():
    p = {
        "total_pct": 3.0,
        "max_dd_pct": -8.0,
        "n": 150,
        "per": {"IBS": {"n": 80, "mean": 0.1}, "TT": {"n": 30, "mean": 0.02}, "GAP": {"n": 20, "mean": 0.1}},
    }
    late = P.FORWARD_START + pd.Timedelta(days=200)
    assert P.verdict(p, late)["state"] == "prolaz"
    assert P.verdict(p | {"max_dd_pct": -13.0}, late)["state"] == "pad"
    assert P.verdict(p, P.FORWARD_START + pd.Timedelta(days=60))["state"] == "premalo"
