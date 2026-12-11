"""Trading Bot overview, unified signal feed and the live ICT models (no network)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.services import ict_live


def _m5(days: int = 6, seed: int = 3) -> pd.DataFrame:
    idx = pd.date_range("2026-12-01 00:00", periods=days * 288, freq="5min", tz="UTC")
    idx = idx[idx.day_of_week < 5]
    rng = np.random.default_rng(seed)
    c = 1.1 + np.cumsum(rng.normal(0, 0.0004, len(idx)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) + rng.random(len(idx)) * 0.0003
    lo = np.minimum(o, c) - rng.random(len(idx)) * 0.0003
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c}, index=idx)


def test_ict_scan_gives_levels_and_known_models():
    bars = _m5()
    sigs = ict_live.scan(bars, "EURUSD", bars.index[0])
    assert sigs, "random walk should produce some ICT setups"
    for s in sigs:
        assert s["model"] in ict_live.MODELS
        risk = abs(s["entry"] - s["stop"])
        assert risk > 0 and abs(abs(s["target"] - s["entry"]) - 2 * risk) < 1e-9
        assert (s["stop"] < s["entry"]) == (s["side"] > 0)
        assert s["phase"] in {"order_ready", "expired", "filled", "tp", "sl", "time"}


def test_ict_run_stores_signals_and_feed_shows_them(client, db):
    bars = _m5()
    now = (bars.index[-1] + pd.Timedelta(minutes=5)).to_pydatetime()
    rep = ict_live.run(db, now=now, frames={"EURUSD": bars})
    assert "novih" in rep["EURUSD"] and rep["GBPUSD"] == "test"  # no frame for GBPUSD -> skipped
    again = ict_live.run(db, now=now, frames={"EURUSD": bars})
    assert again["EURUSD"].endswith("novih 0")  # dedup by key
    d = client.get("/api/signals/feed?days=30").json()
    ict = [x for x in d["items"] if x["source"].startswith("ICT_")]
    assert ict and all(x["enabled"] is False for x in ict)  # failed models are off until the user switches them on
    assert {"entry", "sl", "tp", "reason", "tf"} <= set(ict[0])
    assert d["enabled"]["ICT_FVG"] is False and d["enabled"]["PORTFELJ217"] is True


def test_bots_overview_lists_every_bot(client):
    d = client.get("/api/bots").json()
    keys = [b["key"] for b in d["bots"]]
    assert keys[:4] == ["ibs", "tt", "gap", "trend_h4"]
    ibs = d["bots"][0]
    assert ibs["rule"] and ibs["category"] == "PORTFELJ217" and isinstance(ibs["trades"], list)
    assert client.get("/api/bots/gap").json()["tf"] == "1h"
    assert client.get("/api/bots/nema").status_code == 404
