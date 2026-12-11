"""MT5 demo bridge: ingest is token-protected, demo-only, read-only; the bridge script never trades."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.api import mt5 as mt5_api
from app.services import mt5_data

BRIDGE = Path(__file__).resolve().parents[2] / "scripts" / "mt5_bridge.py"


class _S:
    def __init__(self, token: str) -> None:
        self.mt5_ingest_token = token


def _payload(**kw):
    base = {
        "symbol": "EURUSD",
        "broker_symbol": "EURUSDm",
        "account": {"server": "Exness-MT5Trial", "demo": True},
        "point": 0.00001,
        "digits": 5,
        "server_utc_offset_hours": 2,
        "bars": [
            {"t": 1_764_547_200 + 60 * i, "o": 1.1, "h": 1.1002, "l": 1.0998, "c": 1.1001, "v": 10, "spread": 8}
            for i in range(3)
        ],
    }
    base.update(kw)
    return base


@pytest.fixture
def mt5_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(mt5_data, "out_dir", lambda: tmp_path)
    return tmp_path


def test_ingest_requires_token(client, mt5_dir, monkeypatch):
    monkeypatch.setattr(mt5_api, "get_settings", lambda: _S(""))
    assert client.post("/api/mt5/ingest", json=_payload()).status_code == 503
    monkeypatch.setattr(mt5_api, "get_settings", lambda: _S("secret"))
    assert client.post("/api/mt5/ingest", json=_payload(), headers={"X-Ingest-Token": "nope"}).status_code == 401
    r = client.post("/api/mt5/ingest", json=_payload(), headers={"X-Ingest-Token": "secret"})
    assert r.status_code == 200 and r.json() == {"symbol": "EURUSD", "received": 3, "new": 3}


def test_ingest_rejects_live_accounts_and_unknown_symbols(mt5_dir):
    with pytest.raises(mt5_data.IngestError, match="DEMO"):
        mt5_data.ingest(_payload(account={"server": "Exness-Real", "demo": False}))
    with pytest.raises(mt5_data.IngestError, match="nije dopušten"):
        mt5_data.ingest(_payload(symbol="DOGEUSD"))
    bad = _payload()
    bad["bars"][0]["h"] = 1.0
    with pytest.raises(mt5_data.IngestError, match="neispravnih"):
        mt5_data.ingest(bad)


def test_ingest_dedups_converts_time_and_reports_spread(mt5_dir):
    assert mt5_data.ingest(_payload())["new"] == 3
    assert mt5_data.ingest(_payload())["new"] == 0  # same bars again
    df = mt5_data.load("EURUSD")
    assert df is not None and len(df) == 3
    assert str(df.index[0]) == "2025-11-30 22:00:00"  # server time UTC+2 -> UTC
    row = next(r for r in mt5_data.status()["symbols"] if r["symbol"] == "EURUSD")
    assert row["status"] == "ok" and row["broker_symbol"] == "EURUSDm"
    assert row["spread_median_30d"] == pytest.approx(8e-5)
    assert row["ratio_to_model"] == pytest.approx(8e-5 / 1.2e-4)
    assert next(r for r in mt5_data.status()["symbols"] if r["symbol"] == "US500")["status"] == "no_data"


def test_status_endpoint(client, mt5_dir):
    d = client.get("/api/mt5/status").json()
    assert {r["symbol"] for r in d["symbols"]} == set(mt5_data.SYMBOLS)
    assert "nije financijski savjet" in d["disclaimer"]


def test_bridge_is_read_only_and_demo_only():
    src = BRIDGE.read_text(encoding="utf-8")
    used = {
        n.attr
        for n in ast.walk(ast.parse(src))
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "mt5"
    }
    allowed = {
        "initialize", "last_error", "account_info", "ACCOUNT_TRADE_MODE_DEMO", "symbols_get", "symbol_select",
        "symbol_info", "symbol_info_tick", "copy_rates_range", "TIMEFRAME_M1", "shutdown",
    }  # fmt: skip
    assert used <= allowed, f"most smije samo čitati, a koristi: {sorted(used - allowed)}"
    assert "ACCOUNT_TRADE_MODE_DEMO" in used


def _bridge():
    import importlib.util

    spec = importlib.util.spec_from_file_location("mt5_bridge", BRIDGE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bridge_auto_symbols_and_offset():
    b = _bridge()
    names = ["EURUSD.pro", "EURUSD", "GBPUSD.pro", "XAUUSD.sb", "SPX500", "NAS100", "US30", "GER40", "BTCUSD"]
    m = b.auto_symbols(names)
    assert m["EURUSD"] == "EURUSD" and m["GBPUSD"] == "GBPUSD.pro" and m["XAUUSD"] == "XAUUSD.sb"
    assert m["US500"] == "SPX500" and m["US100"] == "NAS100" and m["US30"] == "US30" and m["DE40"] == "GER40"
    assert "BTCUSD" not in m.values()
    assert b.server_offset_hours(1_000_000 + 2 * 3600 + 30, 1_000_000) == 2.0
    assert b.server_offset_hours(1_000_000 - 3 * 3600, 1_000_000) == -3.0
    assert b.server_offset_hours(1_000_000 + 5000, 1_000_000) is None  # stale tick


def test_mt5_feed_drives_chart_while_fresh(client, mt5_dir, monkeypatch):
    import pandas as pd

    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "mt5_ingest_token", "secret")
    monkeypatch.setattr(get_settings(), "data_mode", "auto")
    now = int(pd.Timestamp.now(tz="UTC").floor("min").timestamp())
    bars = [
        {"t": now - 60 * (600 - i), "o": 5000 + i, "h": 5001 + i, "l": 4999 + i, "c": 5000.5 + i, "spread": 50}
        for i in range(600)
    ]
    mt5_data.ingest(_payload(symbol="US500", broker_symbol="SPX500", point=0.01, server_utc_offset_hours=0, bars=bars))
    assert mt5_data.fresh("US500") and not mt5_data.fresh("EURUSD")
    d = client.get("/api/candles/US500", params={"tf": "1h", "limit": 50}).json()
    assert d["source"] == "mt5" and d["is_demo"] is False and len(d["candles"]) >= 10
    assert d["candles"][-1]["close"] == pytest.approx(5000.5 + 599)
    h = mt5_data.candles("US500", "1h", 50)
    assert (h["high"] >= h["low"]).all() and h.index.tz is not None
    monkeypatch.setattr(mt5_data, "max_age_s", lambda now=None: 0)
    assert not mt5_data.fresh("US500")  # bridge stopped → next source answers
