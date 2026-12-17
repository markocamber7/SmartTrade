from app.core.db import session_factory
from app.services.portfolio import send_dca_reminders


def test_portfolio_flow(client):
    assert client.get("/api/portfolio").json()["risk"]["level"] is None
    a = client.post("/api/portfolio/positions", json={"symbol": "AAPL", "quantity": 10, "avg_price": 150}).json()
    client.post("/api/portfolio/positions", json={"symbol": "BTCUSDT", "quantity": 0.1, "avg_price": 50000})
    client.post("/api/portfolio/positions", json={"symbol": "SPY", "quantity": 5, "avg_price": 500})
    d = client.get("/api/portfolio").json()
    assert len(d["positions"]) == 3 and d["total_value"] > 0 and d["any_demo"]
    assert abs(sum(p["weight"] for p in d["positions"]) - 1) < 1e-9
    assert d["risk"]["level"] in {"Nizak", "Srednji", "Visok"} and d["risk"]["explanation"]
    corr = next(f for f in d["positions"][0]["risk"]["factors"] if f["key"] == "correlation")
    assert "portfelja" in corr["label"]
    assert (
        client.post("/api/portfolio/positions", json={"symbol": "NOPE", "quantity": 1, "avg_price": 1}).status_code
        == 404
    )
    assert (
        client.post("/api/portfolio/positions", json={"symbol": "AAPL", "quantity": -1, "avg_price": 1}).status_code
        == 422
    )
    assert client.delete(f"/api/portfolio/positions/{a['id']}").json()["ok"]


def test_dca_once_per_month(client):
    client.post("/api/portfolio/dca", json={"symbol": "VWCE", "amount": 100, "day_of_month": 1})
    with session_factory()() as db:
        send_dca_reminders(db)
        send_dca_reminders(db)
    log = client.get("/api/notifications/log").json()["items"]
    assert sum(1 for x in log if x["category"] == "DCA") == 1
