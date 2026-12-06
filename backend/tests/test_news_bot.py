"""Round 40: news bot — PROXY surprise is causal, tone z-score, trades and costs, live signals, sources default off."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.models import User
from app.services import news_bot as NBS
from app.services.notifier import source_enabled
from lab import news_bot as NB


def cal(values: list[float], times: list[str]) -> dict:
    months = pd.date_range("2023-01-01", periods=len(values), freq="MS")
    return {
        "events": {"cpi": {"series": "CPI", "transform": "level_diff", "times": times}},
        "series": {"CPI": [[m.date().isoformat(), v] for m, v in zip(months, values, strict=True)]},
    }


def test_surprise_uses_past_only_and_sign():
    vals = list(np.cumsum(1 + 0.3 * np.sin(np.arange(30))))  # about +1 a month
    vals[25] = vals[24] + 10  # hot print for 2025-02 (released in March)
    c = cal(vals, ["2025-03-12T13:30:00+00:00"])
    c["events"]["cpi"]["transform"] = "diff"
    s = NB.surprise_days(c)
    day = pd.Timestamp("2025-03-12", tz="UTC")
    assert s[day] > 0  # stronger USD
    assert NB.rule_signals("A", pd.DataFrame(), "BTCUSDT", c, {})[day] == -1
    later = list(vals)
    later[27] = -100  # changing a LATER value must not change the March surprise
    c2 = cal(later, ["2025-03-12T13:30:00+00:00"])
    c2["events"]["cpi"]["transform"] = "diff"
    assert NB.surprise_days(c2)[day] == pytest.approx(s[day])


def test_tone_signal_threshold():
    idx = pd.date_range("2024-01-01", periods=60, freq="D", tz="UTC")
    tone = pd.Series(np.sin(np.arange(60)) * 0.1, index=idx)
    tone.iloc[50] = 5.0
    sig = NB.tone_signals(tone)
    assert sig.get(idx[50]) == 1 and idx[10] not in sig


def test_trades_cost_and_no_overlap():
    idx = pd.date_range("2025-01-01", periods=10, freq="D", tz="UTC")
    df = pd.DataFrame({"close": np.linspace(100, 109, 10)}, index=idx)
    tr = NB.trades(df, "BTCUSDT", {idx[0]: 1, idx[1]: 1, idx[5]: -1}, hold=3)
    assert [t["day"] for t in tr] == ["2025-01-01", "2025-01-06"]  # the 2nd signal overlaps the first trade
    assert tr[0]["net"] == pytest.approx(103 / 100 - 1 - 0.0018)


def test_live_signals_and_closing(monkeypatch):
    idx = pd.date_range("2026-12-01", periods=6, freq="D", tz="UTC")
    df = pd.DataFrame({"close": [100, 101, 99, 102, 103, 104.0]}, index=idx)
    monkeypatch.setattr(NB, "rule_signals", lambda r, d, s, c, t: {idx[2]: 1} if r == "B" else {})
    sigs = NBS.new_signals({"BTCUSDT": df}, {}, {}, idx[3])
    assert {s["rule"] for s in sigs} == {"B1", "B5"} and sigs[0]["entry"] == 99
    st = {"signals": sigs}
    assert NBS.close_due(st, {"BTCUSDT": df}) == 1  # B1 closes on 12-04, B5 still open
    b1 = next(s for s in st["signals"] if s["rule"] == "B1")
    assert b1["net_pct"] == pytest.approx((102 / 99 - 1 - 0.0018) * 100)


def test_failed_rules_push_off_by_default(db):
    u = User(name="N", token_hash="n1")
    db.add(u)
    db.commit()
    assert source_enabled(u, "NEWS") and not source_enabled(u, "NEWS_ALL")


def test_api(client, monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    j = client.get("/api/news-bot").json()
    assert j["round"] == 40 and j["status"] == "čeka" and "nalog se nikad ne šalje" in j["note"]
