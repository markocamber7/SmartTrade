"""Round 81: RSI(2) paper tracking — forward-start filter, next-close entry and exit, push messages."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.services import rsi2_index as R


def series(n: int = 400) -> pd.Series:
    """Steady uptrend with one sharp 3-day dip near the end, then a rebound."""
    idx = pd.bdate_range("2025-01-01", periods=n)
    c = 100 + 0.2 * np.arange(n, dtype=float)
    c[n - 10 : n - 7] -= np.array([3.0, 6.0, 9.0])
    return pd.Series(c, index=idx)


def test_signal_enters_next_close_and_exits_after_close_above_sma5():
    s = series()
    st = R.track(s, forward_start=str(s.index[0].date()))
    assert st["status"] == "ok"
    tr = st["closed"]
    assert len(tr) == 1
    t = tr[0]
    sig = pd.Timestamp(t["signal_date"])
    ent = pd.Timestamp(t["entry_date"])
    assert s.index.get_loc(ent) == s.index.get_loc(sig) + 1  # entry one close after the signal
    assert t["entry"] == s[ent]
    assert pd.Timestamp(t["exit_date"]) > ent
    assert t["net_pct"] > 0


def test_forward_start_filters_older_signals():
    s = series()
    st = R.track(s, forward_start="2099-01-01")
    assert st["closed"] == [] and st["open"] is None and st["pending_entry"] is None


def test_pending_entry_on_last_close_and_messages_dedup_keys():
    s = series()
    cut = s.iloc[: len(s) - 9]  # last close is the first dip day (the signal close)
    st = R.track(cut, forward_start=str(s.index[0].date()))
    assert st["pending_entry"] is not None and st["rsi2"] < 10 and st["trend_up"]
    data = {"markets": [{"symbol": "US100", "name": "Nasdaq 100", **st}]}
    msgs = R.messages(data)
    assert len(msgs) == 1
    key, title, _ = msgs[0]
    assert key == f"rsi2:in:US100:{st['pending_entry']['signal_date']}"
    assert "NEPOTVRĐENO" in title


def test_too_short_series_is_no_data():
    assert R.track(series(150))["status"] == "nema podataka"


def test_summary_states():
    assert R.summary([{"closed": [{"net_pct": 1.0}]}])["state"] == "premalo"
    many = [{"closed": [{"net_pct": v} for v in [0.5, 0.6, 0.4, 0.7, -0.2] * 7]}]
    assert R.summary(many)["state"] == "prolaz"
    bad = [{"closed": [{"net_pct": v} for v in [-0.5, 0.2] * 16]}]
    assert R.summary(bad)["state"] == "pad"
