"""Round 36: paper tracking of A Donchian H4 — forward-start filter, pending signal, closed bars only, push dedup."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.core.security import ensure_default_user
from app.models import NotificationLog, PushSubscription
from app.services import notifier, trend_h4
from lab.spec5 import common as C
from lab.spec5 import live

CFG = C.load_config()


def h1_trend(n: int, start: str, up: bool = True) -> pd.DataFrame:
    idx = pd.date_range(start, periods=n, freq="1h", tz="UTC")
    rng = np.random.default_rng(3)
    c = 100 + (0.05 if up else -0.05) * np.arange(n) + rng.normal(0, 0.3, n)
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame(
        {"open": o, "high": np.maximum(o, c) + 0.2, "low": np.minimum(o, c) - 0.2, "close": c}, index=idx
    )


def test_h4_from_h1_drops_forming_bar_and_uses_ny_grid():
    h1 = h1_trend(100, "2026-11-02 00:00")
    now = h1.index[-1] + pd.Timedelta(hours=1)
    h4 = live.h4_from_h1(h1, now)
    assert (pd.DatetimeIndex(h4["close_time"]) <= now).all()
    # 17:00 New York rollover: H4 bars start at 22:00/02:00/... UTC in winter (EST)
    assert set(h4.index.hour) <= {22, 2, 6, 10, 14, 18}


def test_track_counts_only_from_forward_start(monkeypatch):
    h1 = h1_trend(24 * 120, "2026-08-01 00:00")
    h4 = live.h4_from_h1(h1, h1.index[-1] + pd.Timedelta(hours=1))
    full = live.track("BTCUSDT", h4, CFG)
    monkeypatch.setattr(live, "FORWARD_START", pd.Timestamp("2026-01-01", tz="UTC"))
    before = live.track("BTCUSDT", h4, CFG)
    assert len(before["closed"]) >= len(full["closed"])
    start = int(pd.Timestamp("2026-12-05", tz="UTC").timestamp())
    assert all(t["signal_time"] >= start for t in full["closed"])


def test_pending_signal_on_newest_bar_and_messages():
    data = {
        "markets": [
            {
                "symbol": "ETHUSDT",
                "status": "ok",
                "pending": {
                    "direction": "long",
                    "signal_time": 1796436000,
                    "entry_est": 1400.0,
                    "sl_est": 1350.0,
                    "atr": 25.0,
                    "reason": "x",
                },
                "closed": [
                    {
                        "direction": "short",
                        "signal_time": 1796400000,
                        "entry_time": 1796400000,
                        "exit_time": 1796420000,
                        "entry": 1420.0,
                        "exit": 1400.0,
                        "sl_initial": 1450.0,
                        "net_r": 0.61,
                        "exit_reason": "trailing SL",
                        "reason": "y",
                    }
                ],
            },
            {"symbol": "EURUSD", "status": "nema podataka: čeka OANDA_API_KEY"},
        ]
    }
    msgs = trend_h4.messages(data)
    assert [m[0] for m in msgs] == ["th4:sig:ETHUSDT:1796436000:long", "th4:close:ETHUSDT:1796400000"]
    assert "NEPOTVRĐENO" in msgs[0][1] and "bez naloga" in msgs[0][2] and "+0.61 R" in msgs[1][1]


def test_summary_states():
    assert live.summarize([{"closed": [{"net_r": 1.0}] * 5}])["state"] == "premalo"
    good = [{"closed": [{"net_r": r} for r in ([1.2, -1.0] * 50 + [1.5] * 10)]}]
    assert live.summarize(good)["state"] == "prolaz"
    bad = [{"closed": [{"net_r": r} for r in [0.5, -1.0] * 60]}]
    assert live.summarize(bad)["state"] == "pad"


@pytest.fixture()
def pushes(db):
    u = ensure_default_user(db)
    u.quiet_start, u.quiet_end = 0, 0
    db.add(PushSubscription(user_id=u.id, endpoint="https://push.example/h4", p256dh="x", auth="y"))
    db.commit()
    calls: list[dict] = []
    notifier.set_sender(lambda sub, payload: calls.append(payload))
    yield u, calls
    notifier.set_sender(notifier.webpush_sender)


def test_run_and_notify_pushes_once_and_respects_toggle(db, pushes, monkeypatch, tmp_path):
    user, calls = pushes
    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    fake = {
        "key": live.KEY,
        "name": live.NAME,
        "backtest": live.BACKTEST,
        "summary": live.summarize([]),
        "markets": [
            {
                "symbol": "BTCUSDT",
                "status": "ok",
                "pending": {
                    "direction": "short",
                    "signal_time": 1796436000,
                    "entry_est": 44000.0,
                    "sl_est": 45000.0,
                    "atr": 500.0,
                    "reason": "x",
                },
                "closed": [],
            }
        ],
    }
    monkeypatch.setattr(live, "run", lambda key="": fake)
    trend_h4.run_and_notify(db)
    trend_h4.run_and_notify(db)  # same signal again -> dedup
    logs = db.query(NotificationLog).filter(NotificationLog.category == "TREND_H4").all()
    assert len(logs) == 1 and logs[0].dedup_key == "th4:sig:BTCUSDT:1796436000:short"
    assert trend_h4.view()["status"] == "ok"
    # the user can switch the source off (Signali -> Tehnika)
    user.signal_sources = {"TREND_H4": False}
    db.commit()
    fake["markets"][0]["pending"]["signal_time"] = 1796450400
    trend_h4.run_and_notify(db)
    assert all(
        lg.status != "sent"
        for lg in db.query(NotificationLog).filter(NotificationLog.dedup_key.like("th4:sig:BTCUSDT:1796450400%"))
    )


def test_forward_view_lists_trend_h4_first(monkeypatch, tmp_path, db):
    from app.services import forward

    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(
        live,
        "run",
        lambda key="": {
            "key": live.KEY,
            "name": live.NAME,
            "backtest": live.BACKTEST,
            "summary": live.summarize([]),
            "markets": [],
        },
    )
    trend_h4.run_and_notify(db)
    s = forward.view()["summary"]
    assert next(iter(s)) == live.KEY and s[live.KEY]["backtest_mean_r"] == pytest.approx(0.104)
