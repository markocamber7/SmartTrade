"""Round 34: blind dry-run test — server-signed sessions, net R after costs, pre-registered state."""

from types import SimpleNamespace

from app.services import blind as B


def test_signed_tag_and_window():
    sig = B.sign(7, "EURUSD", 1_700_000_000)
    tag = f"izazov:slijepo:EURUSD:1700000000:{sig}"
    assert B.is_blind(7, "EURUSD", 1_700_000_000 + 3600, [tag])
    assert not B.is_blind(8, "EURUSD", 1_700_000_000 + 3600, [tag])  # another user
    assert not B.is_blind(7, "GBPUSD", 1_700_000_000 + 3600, [tag])  # another market
    assert not B.is_blind(7, "EURUSD", 1_700_000_000 + 6 * 86400, [tag])  # outside the session window
    assert not B.is_blind(7, "EURUSD", 1_700_000_000, ["izazov:slijepo:EURUSD:1700000000:deadbeef"])
    assert not B.is_blind(7, "EURUSD", 1_700_000_000, ["CISD"])


def test_cost_and_stats_states():
    assert abs(B.cost_r("EURUSD", 1.1000, 1.0990) - 0.18) < 1e-9  # 1.8 pip round trip / 10 pip risk
    assert B.cost_r("BTCUSDT", 100.0, 99.0) > 0.17

    def T(r, blind=True):
        return SimpleNamespace(symbol="EURUSD", entry=1.1, stop=1.099, outcome={"r": r, "blind": blind})

    st = B.stats([T(2.0), T(-1.0), T(5.0, blind=False)])
    assert st["n"] == 2 and st["state"] == "premalo" and abs(st["mean_r"] - (0.5 - 0.18)) < 1e-9
    good = B.stats([T(2.5 if i % 2 else -1.0) for i in range(60)])
    assert good["state"] == "prolaz" and good["n"] == 60
    bad = B.stats([T(1.0 if i % 3 == 0 else -1.0) for i in range(60)])
    assert bad["state"] == "pad"


def test_blind_endpoints(client):
    r = client.post("/api/backtest/blind").json()
    assert r["status"] == "ok" and r["id"].startswith("slijepo:") and r["tf"] == "M15"
    body = {
        "symbol": r["symbol"],
        "timeframe": "M15",
        "direction": "long",
        "time": r["around"] + 3600,
        "entry": 100.0,
        "stop": 99.0,
        "target": 103.0,
        "exit_time": r["around"] + 7200,
        "exit_price": 101.0,
        "exit_reason": "ručno",
        "tags": [f"izazov:{r['id']}"],
    }
    t = client.post("/api/backtest/manual", json=body).json()
    assert t["outcome"]["blind"] is True
    st = client.get("/api/backtest/blind").json()
    assert st["n"] == 1 and st["state"] == "premalo"
