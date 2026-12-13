"""Multi-user: admin-managed users, per-user strategies, per-user live signals, forward-test unlock criteria."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app.services import backtest_lab as BL
from app.services import history as H
from app.services import strategy_builder as SB


def _new_user(client, name="Ana", is_admin=False) -> tuple[int, str]:
    r = client.post("/api/admin/users", json={"name": name, "is_admin": is_admin})
    assert r.status_code == 200, r.text
    return r.json()["user"]["id"], r.json()["token"]


def _as(client, token):
    return {"Authorization": f"Bearer {token}"}


# ------------------------------------------------------------------ users / admin
def test_admin_creates_user_with_one_time_token(client):
    me = client.get("/api/me").json()
    assert me["is_admin"] is True
    uid, token = _new_user(client)
    assert token.startswith("st_") and len(token) > 30
    r = client.get("/api/me", headers=_as(client, token))
    assert r.status_code == 200 and r.json()["name"] == "Ana" and r.json()["is_admin"] is False
    # the token is never listed again (only its hash is stored)
    listed = client.get("/api/admin/users").json()["users"]
    assert {u["id"] for u in listed} >= {1, uid}
    assert all("token" not in u for u in listed)


def test_non_admin_cannot_manage_users(client):
    _, token = _new_user(client)
    assert client.get("/api/admin/users", headers=_as(client, token)).status_code == 403
    assert client.post("/api/admin/users", json={"name": "X"}, headers=_as(client, token)).status_code == 403


def test_deactivate_rotate_delete(client):
    uid, token = _new_user(client)
    assert client.patch(f"/api/admin/users/{uid}", json={"active": False}).status_code == 200
    assert client.get("/api/me", headers=_as(client, token)).status_code == 403
    client.patch(f"/api/admin/users/{uid}", json={"active": True})
    new = client.post(f"/api/admin/users/{uid}/token").json()["token"]
    assert client.get("/api/me", headers=_as(client, token)).status_code == 401
    assert client.get("/api/me", headers=_as(client, new)).status_code == 200
    assert client.delete(f"/api/admin/users/{uid}").status_code == 200
    assert client.get("/api/me", headers=_as(client, new)).status_code == 401


def test_admin_cannot_lock_themselves_out(client):
    assert client.patch("/api/admin/users/1", json={"active": False}).status_code == 400
    assert client.patch("/api/admin/users/1", json={"is_admin": False}).status_code == 400
    assert client.delete("/api/admin/users/1").status_code == 400


# ------------------------------------------------------------------ families / markets
def test_new_families_and_market_rules():
    assert BL.to_config("rsi_rev", {"lo": 20}).params["hi"] == 80
    p = BL.to_config("ma_cross", {"prosjeci": "50/200"}).params
    assert (p["fast"], p["slow"], p["exit"]) == (50, 200, "trail")
    stock = H.Market("SPY", "SPY", "stock", "provider", False, True, "2005-01-03", None)
    assert not SB.compatible("ict_marko_v31", stock)
    assert SB.compatible("donchian", stock)
    cfg, ui = SB.config_for("bollinger", {"tf": "H1", "session": "zg"}, stock)
    assert cfg.params["tf"] == "D" and ui["session"] == "all"  # daily-only market: D, no intraday session filter
    with pytest.raises(ValueError):
        SB.config_for("ict2022", {}, stock)
    assert SB.compatible("ict_marko_v31", H.STATIC["PAXGUSDT"])


def test_log_price_round_trip():
    m = H.STATIC["BTCUSDT"]
    assert H.from_ctx_price(m, H.to_ctx_price(m, 65000.0)) == pytest.approx(65000.0)
    fx = H.STATIC["EURUSD"]
    assert H.to_ctx_price(fx, 1.1) == 1.1


# ------------------------------------------------------------------ per-user strategies
@pytest.fixture()
def sync_jobs(monkeypatch):
    """Run background jobs inline and replace the history backtest with a fixed result (no network in tests)."""
    calls: list = []

    def fake_backtest(db, family, params, symbols, progress=None):
        calls.append((family, symbols))
        return {
            "status": "ok",
            "in_sample": {"n": 40},
            "out_of_sample": {"n": 12, "mean_r": 0.1},
            "oos_pass": False,
            "suspicious": [],
            "verdict": "OOS ne prolazi",
            "validated": False,
        }

    def start(kind, fn, *args):
        BL._job_set("j1", status="running")
        BL._job_set("j1", status="done", result=BL.clean(fn("j1", *args)))
        return "j1"

    monkeypatch.setattr(SB, "backtest", fake_backtest)
    monkeypatch.setattr(BL, "start", start)
    return calls


def test_strategy_crud_is_per_user(client, sync_jobs):
    body = {"name": "Moj RSI", "family": "rsi_rev", "params": {"tf": "H4"}, "symbols": ["BTCUSDT", "ETHUSDT"]}
    r = client.post("/api/strategies", json=body)
    assert r.status_code == 200, r.text
    st = r.json()
    assert st["status"] == "draft" and st["tf"] == "H4" and st["validated"] is False
    assert sync_jobs == [("rsi_rev", ["BTCUSDT", "ETHUSDT"])]
    full = client.get(f"/api/strategies/{st['id']}").json()
    assert full["backtest"]["status"] == "ok" and full["forward"]["execution"]["locked"] is True
    # another user does not see it and cannot touch it
    _, token = _new_user(client)
    assert client.get("/api/strategies", headers=_as(client, token)).json()["items"] == []
    assert client.get(f"/api/strategies/{st['id']}", headers=_as(client, token)).status_code == 404
    assert (
        client.patch(f"/api/strategies/{st['id']}", json={"status": "active"}, headers=_as(client, token)).status_code
        == 404
    )
    # activate → forward test starts now
    a = client.patch(f"/api/strategies/{st['id']}", json={"status": "active"}).json()
    assert a["status"] == "active" and a["activated_at"]
    assert client.patch(f"/api/strategies/{st['id']}", json={"status": "paused"}).json()["status"] == "paused"


def test_strategy_validation(client, sync_jobs):
    bad = {"name": "x", "family": "ict2022", "params": {}, "symbols": ["NOPE"]}
    assert client.post("/api/strategies", json=bad).status_code == 400
    mixed = {"name": "x", "family": "donchian", "params": {}, "symbols": ["BTCUSDT", "AAPL"]}
    r = client.post("/api/strategies", json=mixed)
    assert r.status_code == 400


def test_max_active(client, sync_jobs):
    from app.services.user_signals import MAX_ACTIVE

    ids = []
    for k in range(MAX_ACTIVE + 1):
        r = client.post(
            "/api/strategies", json={"name": f"s{k}", "family": "macd_cross", "params": {}, "symbols": ["BTCUSDT"]}
        )
        ids.append(r.json()["id"])
    for sid in ids[:MAX_ACTIVE]:
        assert client.patch(f"/api/strategies/{sid}", json={"status": "active"}).status_code == 200
    assert client.patch(f"/api/strategies/{ids[-1]}", json={"status": "active"}).status_code == 400


def test_backtest_activate_creates_own_strategy(client, sync_jobs):
    r = client.post("/api/backtest/activate", json={"family": "orb2", "params": {}})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "active" and r.json()["symbols"] == ["EURUSD", "GBPUSD"]
    assert client.get("/api/backtest/families").json()["active"]["family"] == "orb2"
    client.delete("/api/backtest/activate")
    assert client.get("/api/backtest/families").json()["active"] is None


# ------------------------------------------------------------------ live signals only to the owner
def _synthetic_ctx(n: int = 3000):
    from engine.costs import CRYPTO_COST
    from engine.data import Bars, resample
    from engine.strategies.context import Context

    rng = np.random.default_rng(7)
    end = pd.Timestamp.now(tz="UTC").floor("5min")
    idx = pd.date_range(end=end - pd.Timedelta(minutes=5), periods=n, freq="5min")
    c = np.log(30000) + np.cumsum(rng.normal(0, 0.002, n)) + 0.08 * np.sin(np.arange(n) / 120)
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame(
        {"open": o, "high": np.maximum(o, c) + 0.0005, "low": np.minimum(o, c) - 0.0005, "close": c}, index=idx
    )
    m5 = df.assign(close_time=df.index + pd.Timedelta(minutes=5))
    bars = {"M5": Bars.from_frame(m5, "BTCUSDT", "M5")}
    for tf in ("M15", "H1", "H4", "D", "W"):
        bars[tf] = Bars.from_frame(resample(df, tf), "BTCUSDT", tf)
    return Context(bars, CRYPTO_COST)


def test_live_engine_signals_go_to_owner_only(db, monkeypatch):
    from app.core.security import ensure_default_user
    from app.models import TradeSignal, User, UserStrategy
    from app.services import user_signals as US

    admin = ensure_default_user(db)
    other = User(name="B", token_hash="h2")
    db.add(other)
    db.commit()
    ctx = _synthetic_ctx()
    monkeypatch.setattr(US, "live_context", lambda db_, s: (ctx, "test", False))
    sent: list[int] = []
    monkeypatch.setattr(US, "notify", lambda db_, u, *a, **k: sent.append(u.id) or "sent")
    cfg = BL.to_config("macd_cross", {"tf": "H1"})
    st = UserStrategy(
        user_id=admin.id,
        name="MACD",
        family="macd_cross",
        params=cfg.params,
        symbols=["BTCUSDT"],
        market="crypto",
        tf="H1",
        status="active",
        activated_at=datetime.now(UTC) - timedelta(days=9),
    )
    db.add(st)
    db.commit()
    rep = US.run_all(db)
    rows = db.query(TradeSignal).all()
    assert rows, rep
    assert all(r.user_id == admin.id and r.strategy_id == st.id for r in rows)
    assert all(r.entry > 1000 for r in rows)  # stored in real prices, not log
    assert set(sent) <= {admin.id}
    # nothing before activation is counted
    act = int(st.activated_at.timestamp())
    assert all(r.meta["bar_t"] >= act for r in rows)
    # a second run does not duplicate signals
    US.run_all(db)
    assert db.query(TradeSignal).count() == len(rows)


def test_demo_source_gives_no_signals(db, monkeypatch):
    from app.core.security import ensure_default_user
    from app.models import TradeSignal, UserStrategy
    from app.services import user_signals as US

    admin = ensure_default_user(db)
    monkeypatch.setattr(US, "live_context", lambda db_, s: (_synthetic_ctx(), "demo", True))
    cfg = BL.to_config("macd_cross", {"tf": "H1"})
    db.add(
        UserStrategy(
            user_id=admin.id,
            name="x",
            family="macd_cross",
            params=cfg.params,
            symbols=["EURUSD"],
            status="active",
            activated_at=datetime.now(UTC) - timedelta(days=9),
        )
    )
    db.commit()
    rep = US.run_all(db)
    assert db.query(TradeSignal).count() == 0
    assert "DEMO" in str(rep)


def test_forward_unlock_criteria(db):
    from app.core.security import ensure_default_user
    from app.models import TradeSignal, UserStrategy
    from app.services import user_signals as US

    admin = ensure_default_user(db)
    st = UserStrategy(
        user_id=admin.id,
        name="x",
        family="macd_cross",
        params={},
        symbols=["BTCUSDT"],
        status="active",
        activated_at=datetime.now(UTC),
    )
    db.add(st)
    db.commit()
    rs = [1.5, -1.0] * 10
    for k, r in enumerate(rs):
        db.add(
            TradeSignal(
                key=f"k{k}",
                strategy="x",
                symbol="BTCUSDT",
                direction="long",
                phase="closed",
                result_r=r,
                user_id=admin.id,
                strategy_id=st.id,
            )
        )
    db.commit()
    f = US.forward(db, st)
    assert f["closed"] == 20 and not f["criteria"]["n"]["ok"] and not f["criteria_met"]
    for k in range(20, 60):
        db.add(
            TradeSignal(
                key=f"k{k}",
                strategy="x",
                symbol="BTCUSDT",
                direction="long",
                phase="closed",
                result_r=1.5 if k % 3 else -1.0,
                user_id=admin.id,
                strategy_id=st.id,
            )
        )
    db.commit()
    f = US.forward(db, st)
    assert f["criteria_met"] is True
    assert f["execution"]["locked"] is True  # passing never unlocks orders by itself


def test_signals_screen_hides_other_users(client, db):
    from app.models import TradeSignal, User

    other = User(name="B", token_hash="h3")
    db.add(other)
    db.commit()
    db.add(TradeSignal(key="mine-shared", strategy="s", symbol="EURUSD", direction="long", phase="order_ready"))
    db.add(
        TradeSignal(
            key="theirs", strategy="s", symbol="EURUSD", direction="long", phase="order_ready", user_id=other.id
        )
    )
    db.commit()
    keys = {x["id"] for x in client.get("/api/trading/signals").json()["items"]}
    assert len(keys) == 1


def test_backtest_split_uses_time_70_30(monkeypatch):
    ctx = _synthetic_ctx(6000)
    monkeypatch.setattr(SB, "context", lambda db, s, a, b, p=None: (ctx, "test"))
    cfg = BL.to_config("macd_cross", {"tf": "H1"})
    res = SB.backtest(None, "macd_cross", cfg.params, ["BTCUSDT"])
    assert res["status"] == "ok"
    t0, t1 = res["period"]
    assert res["cut"] == int(t0 + 0.7 * (t1 - t0))
    assert res["in_sample"]["n"] + res["out_of_sample"]["n"] == res["all"]["n"]
    assert res["validated"] is False and "out-of-sample" in res["note"]
