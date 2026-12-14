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


def test_strategy_hub_modes_bot_list_push_and_report(client, db):
    bars = _m5()
    now = (bars.index[-1] + pd.Timedelta(minutes=5)).to_pydatetime()
    ict_live.run(db, now=now, frames={"EURUSD": bars})
    d = client.get("/api/strategy-hub").json()
    by = {x["key"]: x for x in d["items"]}
    assert by["TRADING"]["name"] == "SimpleICT strategy" and by["TRADING"]["in_bot"] is False
    assert by["ibs"]["in_bot"] and by["ibs"]["mode"] == "paper" and len(by["ibs"]["push_shared_with"]) == 2
    assert by["ICT_FVG"]["push"] is False and by["ICT_FVG"]["mode"] == "signal"
    # add SimpleICT to the bot as paper, switch ICT FVG pushes on
    r = client.put("/api/strategy-hub/TRADING", json={"in_bot": True, "mode": "paper"}).json()
    assert r["in_bot"] and r["mode"] == "paper"
    r = client.put("/api/strategy-hub/ibs", json={"in_bot": False}).json()
    assert r["in_bot"] is False
    assert client.put("/api/strategy-hub/ICT_FVG", json={"push": True}).json()["push"] is True
    assert client.put("/api/strategy-hub/nema", json={"push": True}).status_code == 404
    assert client.put("/api/strategy-hub/TRADING", json={"mode": "live"}).status_code == 422
    d = client.get("/api/strategy-hub").json()
    by = {x["key"]: x for x in d["items"]}
    assert by["TRADING"]["in_bot"] and not by["ibs"]["in_bot"] and by["tt"]["in_bot"]
    ict = [x for x in d["items"] if x["key"].startswith("ICT_")]
    assert sum(len(x["last"]) for x in ict) > 0 and all(len(x["last"]) <= 10 for x in ict)
    for p in ("dan", "tjedan", "mjesec", "godina"):
        rep = client.get(f"/api/signals/report?period={p}").json()
        assert {"rows", "total_r", "signals"} <= set(rep)
    assert client.get("/api/signals/report?period=stoljece").status_code == 400


def test_take_signal_goes_to_journal_and_skip_is_recorded(client, db):
    bars = _m5()
    now = (bars.index[-1] + pd.Timedelta(minutes=5)).to_pydatetime()
    ict_live.run(db, now=now, frames={"EURUSD": bars})
    items = client.get("/api/signals/feed?days=30").json()["items"]
    a, b = items[0], items[1]
    body = {
        "item_id": a["id"],
        "taken": True,
        "source": a["source"],
        "source_name": a["source_name"],
        "symbol": a["symbol"],
        "side": a["side"],
        "entry": a["entry"],
        "sl": a["sl"],
        "tp": a["tp"],
    }
    r = client.post("/api/signals/take", json=body).json()
    assert r["taken"] and r["trade_id"]
    trades = client.get("/api/desk/trades").json()["items"]
    assert any(t["id"] == r["trade_id"] for t in trades)
    bad = {**body, "item_id": "x1", "sl": a["entry"] + (1 if a["side"] == "long" else -1)}
    assert client.post("/api/signals/take", json=bad).status_code == 400
    assert client.post("/api/signals/take", json={"item_id": b["id"], "taken": False}).json()["taken"] is False
    feed = {x["id"]: x for x in client.get("/api/signals/feed?days=30").json()["items"]}
    assert feed[a["id"]]["taken"] is True and feed[b["id"]]["taken"] is False


def test_strategy_change_request_with_files(client, tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 100
    r = client.post(
        "/api/strategy-hub/TRADING/changes",
        data={"text": "SL ispod sweepa, ne ispod FVG-a"},
        files=[("files", ("slika.png", png, "image/png"))],
    )
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["status"] == "zaprimljeno" and c["files"][0]["type"] == "image/png"
    got = client.get(f"/api/strategy-hub/changes/{c['id']}/files/{c['files'][0]['name']}")
    assert got.status_code == 200 and got.content == png
    assert client.get("/api/strategy-hub/TRADING/changes").json()["items"][0]["id"] == c["id"]
    bad = client.post(
        "/api/strategy-hub/TRADING/changes",
        data={"text": "x"},
        files=[("files", ("a.exe", b"MZ", "application/octet-stream"))],
    )
    assert bad.status_code == 400
    assert client.post("/api/strategy-hub/TRADING/changes", data={"text": " "}).status_code == 400


def test_smt_divergence_and_pref(client):
    from app.services.smt import divergence

    idx = pd.date_range("2026-12-01", periods=30, freq="15min", tz="UTC")
    flat = pd.DataFrame({"open": 1.0, "high": 1.01, "low": 0.99, "close": 1.0}, index=idx)
    swept = flat.copy()
    swept.iloc[-2, swept.columns.get_loc("low")] = 0.98  # new low in the last 5 bars
    t = idx[-1]
    assert divergence(swept, flat, t, "long")["status"] == "potvrđen"
    assert divergence(swept, swept, t, "long")["status"] == "nije"
    assert divergence(flat, flat, t, "short")["status"] == "nije"
    assert divergence(flat.iloc[:10], flat, t, "long")["status"] == "nema podataka"
    r = client.get(f"/api/signals/smt?symbol=EURUSD&side=long&time={int(t.timestamp())}&tf=15m").json()
    assert r["peer"] == "GBPUSD" and r["status"] == "nema podataka"  # tests run on DEMO, which never counts
    assert client.get("/api/signals/smt?symbol=JP225&side=long&time=1").json()["status"] == "nema para"
    assert client.put("/api/strategy-hub/ICT_FVG", json={"smt": True}).json()["smt"] is True


def test_bias_context_fvg_sweep_and_pd():
    from datetime import UTC, datetime, timedelta

    from app.services.bias_context import describe
    from app.services.providers.base import CandleDTO

    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [(1.00, 1.01, 0.99, 1.00)] * 18 + [
        (1.00, 1.02, 1.00, 1.02),  # a: high 1.02
        (1.02, 1.06, 1.02, 1.06),  # impulse
        (1.06, 1.08, 1.04, 1.07),  # c: low 1.04 → bullish FVG 1.02–1.04
        (1.07, 1.075, 1.05, 1.06),
        (1.06, 1.065, 1.03, 1.045),  # dips into the FVG, sweeps prev low 1.05, closes above it? no → inside FVG
    ]
    cs = [CandleDTO(t0 + timedelta(hours=4 * i), o, h, lo, c, 0) for i, (o, h, lo, c) in enumerate(rows)]
    d = describe(cs, "H4")
    texts = [n["text"] for n in d["notes"]]
    assert any("H4 bikovski FVG" in t for t in texts), texts
    assert any("raspona" in t for t in texts)


def test_bias_endpoint(client):
    r = client.get("/api/signals/bias", params={"symbol": "EURUSD", "side": "long", "time": 0})
    assert r.status_code == 200
    j = r.json()
    assert [x["tf"] for x in j["rows"]] == ["W", "D", "H4", "H1"]
    assert j["is_demo"] is True
    assert client.get("/api/signals/bias", params={"symbol": "EURUSD", "side": "x"}).status_code == 400


def test_lab_stats_fill_missing_numbers():
    """Strategies that only had a sentence get winrate / R:R from the saved lab results; nothing is invented."""
    from app.services import lab_stats as L

    assert L.rr_from(0.5, 2.0) == 2.0 and L.rr_from(None, 1.5) is None
    p = L.pool([{"n": 10, "win": 0.5, "mean_r": 0.2, "pf": 1.5}, {"n": 10, "win": 0.4, "mean_r": -0.1, "pf": 0.8}])
    assert p["n"] == 20 and abs(p["total_r"] - 1.0) < 1e-9 and p["pf"] > 1
    bt = L.fill({"expectancy": 0.43, "trades": 159, "win_pct": None, "rr": None, "unit": "%"}, "rsi2")
    if L.for_key("rsi2"):  # lab file present
        assert bt["win_pct"] == 67.9 and bt["rr"] == 0.87 and bt["expectancy"] == 0.43
    assert L.fill(None, "nepostojeci") is None


def test_smt_now_scan_lists_forming_divergence(client, monkeypatch):
    from app.services import smt

    idx = pd.date_range(end=pd.Timestamp.now(tz="UTC").floor("15min"), periods=30, freq="15min")
    flat = pd.DataFrame({"open": 1.0, "high": 1.01, "low": 0.99, "close": 1.0}, index=idx)
    swept = flat.copy()
    swept.iloc[-2, swept.columns.get_loc("high")] = 1.03  # new high in the last 5 bars, the peers did not follow
    monkeypatch.setattr(smt, "_bars", lambda db, s, tf: (swept if s == "EURUSD" else flat, "test"))
    r = smt.now_scan(None, "EURUSD")
    assert r["peers"] == ["GBPUSD", "AUDUSD"] and r["text"] == "SMT se formira"
    assert {(f["peer"], f["side"]) for f in r["found"]} == {("GBPUSD", "short"), ("AUDUSD", "short")}
    assert len(r["checked"]) == 6
    assert smt.now_scan(None, "JP225")["found"] == []
    d = client.get("/api/signals/now/EURUSD").json()
    assert [x["tf"] for x in d["rows"]] == ["W", "D", "H4", "H1"] and d["smt"]["peers"] == ["GBPUSD", "AUDUSD"]
    assert d["overall"] in (-1, 0, 1)
    assert client.get("/api/signals/now/NEPOSTOJI").status_code == 404


def test_smt_now_text_names_both_markets(monkeypatch):
    from app.services import smt

    idx = pd.date_range(end=pd.Timestamp.now(tz="UTC").floor("1h"), periods=30, freq="1h")
    flat = pd.DataFrame({"open": 1.0, "high": 1.01, "low": 0.99, "close": 1.0}, index=idx)
    swept = flat.copy()
    swept.iloc[-1, swept.columns.get_loc("low")] = 0.95
    monkeypatch.setattr(smt, "_bars", lambda db, s, tf: (swept if s == "GBPUSD" else flat, "test"))
    f = smt.now_scan(None, "EURUSD")["found"]
    assert f and f[0]["text"] == "bikovski SMT: GBPUSD je probio dno zadnjih 20 svijeća, a EURUSD nije"
