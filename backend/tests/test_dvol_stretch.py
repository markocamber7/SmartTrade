from datetime import UTC, datetime

import numpy as np
import pandas as pd

from app.services import dvol_stretch as D


def _synthetic(n: int = 700, seed: int = 1) -> tuple[pd.Series, pd.Series]:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2023-01-01", periods=n, freq="D")
    px = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.001, 0.03, n))), index=idx)
    vol = pd.Series(50 * np.exp(np.cumsum(rng.normal(0, 0.06, n))), index=idx)
    return px, vol


def test_track_matches_lab_rule():
    from lab.dvol101 import trades

    for seed in range(5):
        px, vol = _synthetic(seed=seed)
        got = D.track(px, vol, forward_start="2000-01-01")
        ref = trades(px, vol)
        assert len(got["closed"]) == len(ref)
        for a, (_, b) in zip(got["closed"], ref.iterrows(), strict=True):
            assert a["entry_date"] == str(b.t_in.date())
            assert a["exit_date"] == str(b.t_out.date())
            assert abs(a["net_pct"] - b.net * 100) < 1e-9


def test_forward_start_excludes_old_signals():
    px, vol = _synthetic(seed=3)
    out = D.track(px, vol, forward_start="2100-01-01")
    assert out["status"] == "ok" and out["closed"] == [] and out["open"] is None


def test_fetch_drops_today_and_parses():
    now = datetime(2026, 12, 11, 3, tzinfo=UTC)
    days = pd.date_range("2025-10-01", "2026-12-11", freq="D")

    def get(url, params):
        ms = [int(d.timestamp() * 1000) for d in days]
        if "klines" in url:
            return [[t, 1, 2, 0.5, 100.0 + i, 0, 0, 1e6] for i, t in enumerate(ms)]
        return {"result": {"data": [[t, 50, 51, 49, 50.0 + i % 7] for i, t in enumerate(ms)]}}

    px, vol = D.fetch("BTC", now, get)
    assert px.index.max() == pd.Timestamp("2026-12-10")
    assert vol.index.max() == pd.Timestamp("2026-12-10")
    data = D.run(now, get)
    assert [m["symbol"] for m in data["markets"]] == ["BTC", "ETH"]
    assert data["summary"]["state"] == "premalo"


def test_messages_entry_and_close_keys():
    data = {
        "markets": [
            {
                "status": "ok",
                "symbol": "ETH",
                "date": "2026-12-12",
                "price": 3000.0,
                "dvol": 80.0,
                "open": {"entry_date": "2026-12-12", "entry": 3000.0},
                "closed": [
                    {
                        "entry_date": "2026-12-01",
                        "entry": 2900.0,
                        "exit_date": "2026-12-03",
                        "exit": 3000.0,
                        "net_pct": 3.27,
                    }
                ],
            }
        ]
    }
    keys = [k for k, _, _ in D.messages(data)]
    assert keys == ["dvol:in:ETH:2026-12-12", "dvol:close:ETH:2026-12-01"]


def test_summary_states():
    assert D.summary([{"closed": []}])["state"] == "premalo"
    good = [{"closed": [{"net_pct": 1.0 + (i % 3) * 0.1} for i in range(40)]}]
    assert D.summary(good)["state"] == "prolaz"
    bad = [{"closed": [{"net_pct": -1.0 + (i % 3) * 0.1} for i in range(40)]}]
    assert D.summary(bad)["state"] == "pad"
