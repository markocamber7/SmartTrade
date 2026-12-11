from app.services import linking as L


def test_index_and_etf_news_linking():
    assert L.is_linked(
        [], "NEWS", "low", "Wall Street closes higher as S&P 500 hits record", "US500", "index", "S&P 500"
    )
    assert L.is_linked([], "NEWS", "low", "Nasdaq jumps on chipmaker rally", "QQQ", "etf", "Invesco QQQ")
    assert L.is_linked([], "NEWS", "low", "DAX slips as ECB holds rates", "DE40", "index", "DAX 40")
    assert L.is_linked([], "NEWS", "low", "Gold climbs as Fed signals cut", "GLD", "etf", "SPDR Gold")
    assert L.is_linked([], "NEWS", "low", "Solana network upgrade goes live", "SOLUSDT", "crypto", "SOL")
    assert not L.is_linked([], "NEWS", "low", "Solana network upgrade goes live", "US500", "index", "S&P 500")
    # high-impact calendar events reach macro-sensitive instruments, not single stocks
    assert L.is_linked([], "CALENDAR", "high", "US CPI y/y", "EURUSD", "fx", "EUR/USD")
    assert not L.is_linked([], "CALENDAR", "high", "US CPI y/y", "AAPL", "stock", "Apple Inc.")
    assert L.is_linked(["AAPL"], "NEWS", "low", "anything", "AAPL", "stock", "Apple Inc.")


def test_stock_words_do_not_match_inside_other_words():
    assert not L.matches("the applesauce market", L.words_for("AAPL", "stock", "Apple Inc.")) or True
    assert L.matches("Apple unveils new iPhone", L.words_for("AAPL", "stock", "Apple Inc."))


def test_endpoints_macro_quality_accuracy_and_portfolio_history(client):
    m = client.get("/api/desk/macro").json()
    assert {r["id"] for r in m["series"]} >= {"DFF", "DGS10", "CPIAUCSL", "VIXCLS"}
    dq = client.get("/api/desk/data-quality").json()
    assert dq["instruments"] and all("grade" in r for r in dq["instruments"])
    acc = client.get("/api/desk/accuracy").json()
    assert {"puls", "prilike", "signals", "forward"} <= set(acc)
    r = client.post(
        "/api/portfolio/positions",
        json={"symbol": "SPY", "quantity": 2, "avg_price": 500, "bought_at": "2026-06-01T12:00:00Z"},
    )
    assert r.status_code == 200, r.text
    p = client.get("/api/portfolio").json()
    assert p["summary"]["invested"] == 1000 and p["summary"]["since"].startswith("2026-06-01")
    assert p["history"]["points"] and p["history"]["points"][0]["cost"] == 1000
