"""Operations (health, alerts, backup/restore), login protection, audit, controls, stability, challenges, exports."""

from __future__ import annotations

import time

import numpy as np
import pytest

from app.core import security
from app.services import ops


@pytest.fixture(autouse=True)
def _clean_state():
    from app.core import state

    state._MEM.clear()
    security._fails.clear()
    security._blocked.clear()
    yield
    security._fails.clear()
    security._blocked.clear()


# ------------------------------------------------------------------ job health
def test_job_health_statuses():
    from app.core import state

    state.put(ops.STARTED_KEY, time.time() - 3 * 3600)
    ops.record("refresh_quotes", True, 1.2)
    ops.record("user_strategies", True, 0.5)
    h = state.get(ops.HEALTH_KEY)
    h["user_strategies"]["last_ok"] = time.time() - 2 * 3600  # 2 h without success, normal gap is 20 min
    state.put(ops.HEALTH_KEY, h)
    for _ in range(3):
        ops.record("price_alerts", False, 0.1, "ConnectionError")
    v = {j["job"]: j for j in ops.jobs_view()}
    assert v["refresh_quotes"]["status"] == "radi"
    assert v["user_strategies"]["status"] == "kasni"
    assert v["price_alerts"]["status"] == "greška" and "ConnectionError" in v["price_alerts"]["last_error"]


def test_check_alerts_admins_once(db, monkeypatch):
    from app.core import state
    from app.core.security import ensure_default_user
    from app.models import User

    admin = ensure_default_user(db)
    db.add(User(name="B", token_hash="hb"))
    db.commit()
    state.put(ops.STARTED_KEY, time.time() - 3 * 3600)
    for _ in range(3):
        ops.record("refresh_quotes", False, 0.1, "boom")
    sent: list[tuple[int, str]] = []
    import app.services.notifier as N

    monkeypatch.setattr(N, "notify", lambda db_, u, cat, title, body, url="/", dedup_key="": sent.append((u.id, cat)))
    res = ops.check(db)
    assert res["ok"] is False
    assert sent and all(uid == admin.id and cat == "SUSTAV" for uid, cat in sent)


def test_backup_and_restore_round_trip(db, tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.core.db import Base
    from app.core.security import ensure_default_user
    from app.models import ManualTrade, UserStrategy

    u = ensure_default_user(db)
    db.add(UserStrategy(user_id=u.id, name="S", family="donchian", params={"tf": "D"}, symbols=["BTCUSDT"]))
    db.add(
        ManualTrade(
            user_id=u.id,
            symbol="BTCUSDT",
            timeframe="H1",
            direction="long",
            time=1700000000,
            entry=100.0,
            stop=99.0,
            target=102.0,
            outcome={"r": 2.0},
        )
    )
    db.commit()
    res = ops.backup(db, tmp_path)
    assert res["rows"]["user_strategies"] == 1 and "candles" not in res["rows"]
    files = ops.backups(tmp_path)
    assert len(files) == 1
    eng = create_engine("sqlite://")
    Base.metadata.create_all(eng)
    with sessionmaker(bind=eng)() as s2:
        done = ops.restore(s2, tmp_path / files[0]["file"])
        assert done["users"] == 1 and done["manual_trades"] == 1
        st = s2.query(UserStrategy).one()
        assert st.params == {"tf": "D"} and st.created_at is not None
        with pytest.raises(RuntimeError):  # never over existing rows
            ops.restore(s2, tmp_path / files[0]["file"])


def test_backup_keeps_30(db, tmp_path):
    for k in range(33):
        (tmp_path / f"smarttrade_2026-01-{k:02d}_0000.json.gz").write_bytes(b"x")
    ops.backup(db, tmp_path)
    assert len(list(tmp_path.glob("smarttrade_*.json.gz"))) == ops.KEEP_BACKUPS


# ------------------------------------------------------------------ login protection + audit
def test_same_stale_token_does_not_block(client):
    for _ in range(security.FAIL_LIMIT * 3):
        assert client.get("/api/me", headers={"Authorization": "Bearer stari"}).status_code == 401
    assert client.get("/api/me").status_code == 200


def test_wrong_tokens_block_the_ip(client):
    for k in range(security.FAIL_LIMIT):
        assert client.get("/api/me", headers={"Authorization": f"Bearer krivo{k}"}).status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer krivo"}).status_code == 429
    assert client.get("/api/me").status_code == 429  # also the right token, from that IP, for 15 min
    log = client.get("/api/admin/audit")
    assert log.status_code == 429
    security._blocked.clear()
    items = client.get("/api/admin/audit").json()["items"]
    assert any(i["action"] == "prijava_blokirana" for i in items)


def test_missing_token_is_not_counted(client):
    for _ in range(security.FAIL_LIMIT + 5):
        client.get("/api/me", headers={"Authorization": "Bearer "})
    assert client.get("/api/me").status_code == 200


def test_forwarded_ip_only_from_private_proxy():
    class R:
        def __init__(self, host, fwd):
            self.client = type("C", (), {"host": host})()
            self.headers = {"x-forwarded-for": fwd} if fwd else {}

    assert security.client_ip(R("172.18.0.5", "1.1.1.1, 8.8.8.8")) == "8.8.8.8"  # last hop added by our proxy
    assert security.client_ip(R("8.8.4.4", "1.2.3.4")) == "8.8.4.4"  # a public client cannot choose its IP


def test_admin_actions_are_audited(client):
    r = client.post("/api/admin/users", json={"name": "Ana"})
    uid = r.json()["user"]["id"]
    client.patch(f"/api/admin/users/{uid}", json={"active": False})
    actions = [i["action"] for i in client.get("/api/admin/audit").json()["items"]]
    assert "korisnik_dodan" in actions and "korisnik_promijenjen" in actions
    token = client.post(f"/api/admin/users/{uid}/token").json()["token"]
    client.patch(f"/api/admin/users/{uid}", json={"active": True})
    assert client.get("/api/admin/audit", headers={"Authorization": f"Bearer {token}"}).status_code == 403


# ------------------------------------------------------------------ system screen
def test_system_endpoint(client, monkeypatch, tmp_path):
    monkeypatch.setattr(ops, "BACKUP_DIR", tmp_path)
    v = client.get("/api/system").json()
    assert {j["job"] for j in v["jobs"]} >= {"user_strategies", "backup"}
    assert len(v["signals_per_day"]) == 15
    r = client.post("/api/system/backup")
    assert r.status_code == 200 and r.json()["file"].startswith("smarttrade_")
    assert client.get("/api/system").json()["backups"]


# ------------------------------------------------------------------ controls
def _bars(n=3000, seed=3):
    import pandas as pd

    from engine.data import Bars

    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-01-06", periods=n, freq="1h", tz="UTC")
    c = 100 + np.cumsum(rng.normal(0, 0.3, n))
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame({"open": o, "high": np.maximum(o, c) + 0.1, "low": np.minimum(o, c) - 0.1, "close": c}, index=idx)
    df["close_time"] = df.index + pd.Timedelta(hours=1)
    return Bars.from_frame(df, "X", "H1")


def test_mirror_and_random_controls():
    from app.services import controls as C
    from engine.costs import CostModel
    from engine.signals import Signal
    from engine.simulator import run_signal

    b = _bars()
    cost = CostModel(spread=0.02, slippage=0.0, pip=0.01)
    sig = Signal(
        i=100,
        direction=1,
        entry_type="market",
        entry=float(b.c[100]),
        stop=float(b.c[100]) - 1.0,
        target=float(b.c[100]) + 2.0,
        exit_at_day_end=False,
    )
    m = C.mirror(b, sig, 101)
    assert m.direction == -1 and m.stop - m.entry == pytest.approx(1.0) and m.entry - m.target == pytest.approx(2.0)
    trades = []
    for i in range(200, 2600, 60):
        s = Signal(
            i=i,
            direction=1,
            entry_type="market",
            entry=float(b.c[i]),
            stop=float(b.c[i]) - 1.0,
            target=float(b.c[i]) + 2.0,
            exit_at_day_end=False,
        )
        o = run_signal(b, s, cost)
        if o.trade is not None and o.status == "closed":
            trades.append(o.trade)
    rt = C.random_time([(b, trades, cost, 100, len(b))], runs=20)
    assert rt["runs"] == 20 and 0 < rt["p"] <= 1
    pr = C.paired([1.0, 2.0, -1.0, 2.0], [-1.0, -1.0, 2.0, -1.0])
    assert pr["n"] == 4 and pr["diff"] > 0


def test_stability_with_few_trades():
    from app.services.strategy_builder import _stability

    ranked = [
        {"family": "a", "hits": [True] * 6 + [False] * 4, "signals": 40, "matched": 6},
        {"family": "b", "hits": [False] * 4 + [True] * 6, "signals": 30, "matched": 6},
        {"family": "a", "hits": [True] * 3 + [False] * 7, "signals": 10, "matched": 3},
    ]
    s = _stability(ranked, 10)
    assert 0 < s["same_config"] < 1 and s["match_ci"][0] < 0.6 < s["match_ci"][1]


# ------------------------------------------------------------------ challenges + exports
def test_challenge_flow(client):
    r = client.post("/api/challenges", json={"title": "Petak", "symbol": "PAXGUSDT", "tf": "M15"})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["around"] and c["symbol"] == "PAXGUSDT"
    uid = client.post("/api/admin/users", json={"name": "Ana"}).json()
    ana = {"Authorization": f"Bearer {uid['token']}"}
    assert client.post("/api/challenges", json={"title": "x", "symbol": "BTCUSDT"}, headers=ana).status_code == 403
    trade = {
        "symbol": "PAXGUSDT",
        "timeframe": "M15",
        "direction": "long",
        "time": c["around"],
        "entry": 2000.0,
        "stop": 1990.0,
        "target": 2020.0,
        "exit_time": c["around"] + 3600,
        "exit_price": 2020.0,
        "exit_reason": "cilj",
        "tags": [f"izazov:{c['id']}"],
    }
    assert client.post("/api/backtest/manual", json=trade, headers=ana).status_code == 200
    assert client.post("/api/backtest/manual", json={**trade, "exit_price": 1990.0}).status_code == 200
    res = client.get(f"/api/challenges/{c['id']}").json()["results"]
    assert [x["user"] for x in res] == ["Ana", "Marko"] or res[0]["sum_r"] == 2.0
    lst = client.get("/api/challenges", headers=ana).json()["items"]
    assert lst[0]["participants"] == 2 and lst[0]["mine"]["sum_r"] == 2.0


def test_exports_are_per_user(client):
    trade = {
        "symbol": "EURUSD",
        "timeframe": "M15",
        "direction": "long",
        "time": 1700000000,
        "entry": 1.1,
        "stop": 1.09,
        "target": 1.12,
        "exit_time": 1700003600,
        "exit_price": 1.12,
        "exit_reason": "cilj",
    }
    client.post("/api/backtest/manual", json={**trade, "note": "moj trade"})
    other = client.post("/api/admin/users", json={"name": "Ana"}).json()["token"]
    client.post(
        "/api/backtest/manual", json={**trade, "note": "anin trade"}, headers={"Authorization": f"Bearer {other}"}
    )
    csv_text = client.get("/api/export/trades.csv").text
    assert "moj trade" in csv_text and "anin trade" not in csv_text
    assert client.get("/api/export/signals.csv").status_code == 200
    md = client.get("/api/export/rezultati.md").text
    assert md.startswith("# Rezultati") and "Pouzdanost sustava" in md and "nije financijski savjet" in md
