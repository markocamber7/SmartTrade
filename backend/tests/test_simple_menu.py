"""Simplified menu: element search, per-element fundamentals and quant, accuracy explanations."""

from __future__ import annotations

import numpy as np
import pandas as pd


def test_search_aliases_and_names(client):
    items = client.get("/api/search", params={"q": "SP500"}).json()["items"]
    assert items and items[0]["symbol"] == "US500"
    assert client.get("/api/search", params={"q": "zlato"}).json()["items"][0]["symbol"] == "XAUUSD"
    assert client.get("/api/search", params={"q": "bitcoin"}).json()["items"][0]["symbol"] == "BTCUSDT"
    assert client.get("/api/search", params={"q": "nepostojeciXYZ"}).json()["items"] == []
    assert len(client.get("/api/search", params={"q": "", "limit": 5}).json()["items"]) <= 5


def test_fundamental_for_one_element(client):
    r = client.get("/api/fundamental/symbol/US500")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["symbol"] == "US500"
    assert {"macro_why", "micro_why", "news", "history"} <= d.keys()
    assert isinstance(d["news"], list)
    assert client.get("/api/fundamental/symbol/NEPOSTOJI").status_code == 404


def test_quant_report_for_one_element(client, monkeypatch):
    from app.services import quant as QS

    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2022-01-03", periods=900)
    lp = pd.Series(np.log(100) + np.cumsum(rng.normal(0.0003, 0.01, len(idx))), index=idx)
    monkeypatch.setattr(
        QS, "daily_log_prices", lambda db, s: {"series": lp, "source": "test", "asset_class": "index", "demo": False}
    )
    d = client.get("/api/quant/symbol/US500").json()
    assert d["ok"] is True and d["symbol"] == "US500" and d["days"] > 800
    assert d["momentum_signal"] in ("gore", "dolje") and d["variance_ratio"] and d["character"]
    assert 0 < d["vol_annual"] < 1 and d["max_drawdown"] <= 0
    assert "nije financijski savjet" in d["disclaimer"]
    monkeypatch.setattr(QS, "daily_log_prices", lambda db, s: {"error": "nema podataka"})
    assert client.get("/api/quant/symbol/US500").json()["ok"] is False


def test_accuracy_explains_empty_and_lists_my_strategies(client, db):
    from app.core.security import ensure_default_user
    from app.models import UserStrategy

    u = ensure_default_user(db)
    db.add(UserStrategy(user_id=u.id, name="Moja", family="donchian", params={}, symbols=["BTCUSDT"]))
    db.commit()
    d = client.get("/api/desk/accuracy").json()
    assert d["why_empty"] and any("TWELVEDATA" in w for w in d["why_empty"])
    assert d["bench_real"] is False
    assert [m["name"] for m in d["mine"]] == ["Moja"] and d["mine"][0]["closed"] == 0


def test_evaluate_direction_without_benchmark(db):
    from app.models import NewsRecommendation
    from app.services import news_desk as ND

    db.add_all(
        [
            NewsRecommendation(
                symbol="XAUUSD", rec="KUPI", confidence="srednja", outcomes={"1": {"ret": 0.01, "bench": None}}
            ),
            NewsRecommendation(
                symbol="XAUUSD", rec="PRODAJ", confidence="srednja", outcomes={"1": {"ret": 0.02, "bench": None}}
            ),
            NewsRecommendation(
                symbol="AAPL", rec="KUPI", confidence="niska", is_demo=True, outcomes={"1": {"ret": 0.5}}
            ),
        ]
    )
    db.commit()
    e = ND.evaluate(db)
    h1 = e["horizons"]["1"]
    assert e["n_recs"] == 2 and e["n_demo"] == 1
    assert h1["n"] == 0 and h1["n_direction"] == 2  # no S&P comparison without a real benchmark
    assert h1["hit_direction"] == 0.5 and abs(h1["mean_direction"] - (-0.005)) < 1e-12


def test_signal_list_marks_mine(client):
    items = client.get("/api/trading/signals").json()["items"]
    assert all({"mine", "strategy", "strategy_id"} <= x.keys() for x in items)
