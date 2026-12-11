from app.core.db import session_factory
from app.services.trading import run_live_engine


def test_overview_unverified_by_default_or_from_lab(client):
    d = client.get("/api/trading/overview").json()
    s = d["strategy"]
    assert s["family"] and "validated" in s
    assert "nije financijski savjet" in d["disclaimer"]


def test_live_view_demo_is_labelled(client):
    d = client.get("/api/trading/live/EURUSD").json()
    assert d["status"] == "ok" and d["is_demo"] is True
    assert len(d["candles"]) == 288
    assert d["phase"] in {"čeka", "zone_touched", "trigger", "order_ready", "filled"}


def test_live_engine_job_runs_and_stores_signals(client):
    with session_factory()() as db:
        rep = run_live_engine(db)
    assert set(rep) == {"EURUSD", "GBPUSD"}
    items = client.get("/api/trading/signals").json()["items"]
    assert all(i["is_demo"] for i in items)


def test_history_endpoint(client):
    d = client.get("/api/trading/history?limit=5").json()
    assert "total" in d and len(d["items"]) <= 5


def test_trend_endpoint(client):
    d = client.get("/api/trading/trend").json()
    assert d["validated"] is False and "nije financijski savjet" in d["disclaimer"]
    assert d["status"] in ("ok", "no_data")


def test_crypto_trend_endpoint(client):
    d = client.get("/api/trading/crypto-trend").json()
    assert d["validated"] is False and len(d["coins"]) == 42
    assert all(c["status"] in ("ok", "no_data") for c in d["coins"])


def test_forward_endpoint(client):
    d = client.get("/api/trading/forward").json()
    assert "summary" in d and "trades" in d


def test_taken_trades_and_guard(client):
    r = client.post(
        "/api/desk/trades", json={"symbol": "EURUSD", "direction": "long", "entry": 1.10, "stop": 1.09, "target": 1.12}
    )
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    bad = client.post("/api/desk/trades", json={"symbol": "EURUSD", "direction": "long", "entry": 1.10, "stop": 1.11})
    assert bad.status_code == 400
    c = client.put(f"/api/desk/trades/{tid}/close", json={"exit_price": 1.12}).json()
    assert c["r"] == 2.0 and c["pnl_pct"] == 2.0 and c["status"] == "zatvoren"
    t = client.get("/api/desk/trades").json()
    assert t["stats"]["closed"] == 1 and t["stats"]["sum_r"] == 2.0
    assert t["guard"]["used_today"] == 0.01


def test_crypto_trend_paper_records_only_trades_after_start(monkeypatch, tmp_path):
    from app.services import crypto_trend as ct

    monkeypatch.setattr(ct, "out_dir", lambda: tmp_path)
    coins = [
        {
            "symbol": "BTCUSDT",
            "status": "ok",
            "is_demo": False,
            "position": None,
            "_closed": [{"direction": "long", "entry_date": "2026-11-01", "exit_date": "2026-11-20", "r": 1.5}],
        },
        {
            "symbol": "ETHUSDT",
            "status": "ok",
            "is_demo": True,
            "position": None,
            "_closed": [{"direction": "long", "entry_date": "2026-12-10", "exit_date": "2026-12-20", "r": 2.0}],
        },
    ]
    assert ct.update_paper(coins, "2026-12-07") == []  # BTC trade began before tracking; ETH is demo
    coins[0]["_closed"].append({"direction": "short", "entry_date": "2026-12-08", "exit_date": "2026-12-15", "r": -1.0})
    new = ct.update_paper(coins, "2026-12-16")
    assert [t["entry_date"] for t in new] == ["2026-12-08"] and ct.update_paper(coins, "2026-12-17") == []
    p = ct.paper_view()
    assert p["since"] == "2026-12-07" and p["n"] == 1 and p["mean_r"] == -1.0
    assert ct.size(100.0, 95.0)["units"] == 5.0  # 25 USD risk / 5


def test_crypto_trend_universe_top_by_volume(monkeypatch, tmp_path):
    import numpy as np
    import pandas as pd

    from app.services import crypto_trend as ct

    monkeypatch.setattr(ct, "out_dir", lambda: tmp_path)
    monkeypatch.setattr(ct, "TOP", 2)
    monkeypatch.setattr(ct.time, "sleep", lambda _s: None)
    pairs = [("AAAUSDT", "AAA"), ("BBBUSDT", "BBB"), ("CCCUSDT", "CCC"), ("USDCUSDT", "USDC"), ("ETHUPUSDT", "ETHUP")]
    info = {
        "symbols": [{"symbol": s, "baseAsset": b, "quoteAsset": "USDT", "status": "TRADING"} for s, b in pairs]
        + [{"symbol": "OLDUSDT", "baseAsset": "OLD", "quoteAsset": "USDT", "status": "BREAK"}]
    }
    monkeypatch.setattr(ct, "_get", lambda url, params=None: info)
    vol = {"AAAUSDT": 5e6, "BBBUSDT": 1e6, "CCCUSDT": 9e6}
    days = {"AAAUSDT": 300, "BBBUSDT": 300, "CCCUSDT": 60}  # CCC too young despite top volume
    asked: list[str] = []

    def fetch(sym: str) -> pd.DataFrame:
        asked.append(sym)
        n = days[sym]
        idx = pd.date_range("2026-01-01", periods=n, freq="D", tz="UTC")
        c = 100 * np.exp(np.linspace(0, 0.5, n)) * (1 + 0.02 * np.sin(np.arange(n)))
        return pd.DataFrame({"open": c, "high": c * 1.02, "low": c * 0.98, "close": c, "qvol": vol[sym]}, index=idx)

    st = ct.refresh_universe(fetch)
    assert sorted(asked) == ["AAAUSDT", "BBBUSDT", "CCCUSDT"]  # stablecoin, leveraged and delisted skipped
    assert st["universe"] == ["AAAUSDT", "BBBUSDT"]
    assert all(c["in_universe"] and c["in_universe_since"] == st["date"] for c in st["coins"])
    v = ct.view(None)  # type: ignore[arg-type]  # state present → no DB access
    assert [c["symbol"] for c in v["coins"]] == ["AAAUSDT", "BBBUSDT"] and "top 2" in v["name"]
