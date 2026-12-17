"""Prop-firm protection: limits on the user's own logged trades filter signal pushes (never orders)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models import ExecutedTrade, NewsItem, User
from app.services import prop as P

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def _user(db, **rules) -> User:
    rules = {"enabled": True, **rules}  # the guard is off by default; these tests check it when switched on
    u = User(name="P", token_hash=f"p{len(rules)}{id(rules)}", prop_rules=rules)
    db.add(u)
    db.commit()
    return u


def _trade(db, u, r, risk=1.0, opened=NOW - timedelta(hours=2), closed=True):
    db.add(
        ExecutedTrade(
            user_id=u.id,
            symbol="XAUUSD",
            direction="long",
            opened_at=opened,
            entry=2000,
            stop=1990,
            risk_pct=risk,
            closed_at=opened + timedelta(minutes=30) if closed else None,
            r=r if closed else None,
        )
    )
    db.commit()


def test_clean_clamps_and_drops_unknown():
    out = P.clean({"daily_loss_pct": 99, "risk_pct": 0, "max_trades_day": 2.7, "hack": 1, "start": "2026-11-01"})
    assert out == {"daily_loss_pct": 20.0, "risk_pct": 0.05, "max_trades_day": 2, "start": "2026-11-01"}


def test_currencies_per_market():
    assert P.currencies("EURUSD") == {"EUR", "USD"}
    assert P.currencies("XAUUSD") == {"USD"} and P.currencies("US500") == {"USD"} and P.currencies("BTCUSDT") == {"USD"}


def test_fresh_account_is_allowed(db):
    u = _user(db)
    st = P.status(db, u, "XAUUSD", NOW)
    assert st["allowed"] and st["day_left_pct"] == 4.0 and st["trades_today"] == 0


def test_daily_loss_counts_closed_losses_and_open_risk(db):
    u = _user(db, risk_pct=0.5)
    _trade(db, u, -1.0, risk=2.0)  # -2 %
    _trade(db, u, None, risk=1.0, closed=False)  # 1 % still at risk
    st = P.status(db, u, "XAUUSD", NOW)
    assert st["day_used_pct"] == 3.0 and st["allowed"]  # 3 + 0.5 <= 4
    _trade(db, u, -1.0, risk=1.0)  # 4 % used: the next 0.5 % would go over
    ok, why, reasons = P.gate(db, u, "XAUUSD", NOW)
    assert not ok and "dnevni gubitak" in why and "daily" in {x["code"] for x in reasons}


def test_total_loss_from_start_and_trade_count(db):
    u = _user(db, max_loss_pct=1.5, max_trades_day=2, daily_loss_pct=10, start="2026-11-01")
    _trade(db, u, -1.0, risk=1.5, opened=NOW - timedelta(days=5))
    _trade(db, u, -1.0, risk=1.0, opened=NOW - timedelta(days=60))  # before the start: not counted
    assert P.status(db, u, None, NOW)["total_used_pct"] == 1.5
    _trade(db, u, 1.0, risk=1.0)
    _trade(db, u, -1.0, risk=1.0)
    st = P.status(db, u, None, NOW)
    codes = {x["code"] for x in st["reasons"]}
    assert "count" in codes and "total" in codes and not st["allowed"]


def test_losses_in_a_row_pause_until_tomorrow(db):
    u = _user(db, max_trades_day=10, daily_loss_pct=20)
    for _ in range(3):
        _trade(db, u, -1.0, risk=0.25)
    assert "row" in {x["code"] for x in P.status(db, u, None, NOW)["reasons"]}
    assert P.status(db, u, None, NOW + timedelta(days=1))["allowed"]


def test_high_impact_news_blocks_matching_markets_only(db):
    u = _user(db)
    db.add(
        NewsItem(
            title="USD: CPI m/m",
            url="https://www.forexfactory.com/calendar",
            source="Forex Factory",
            published_at=NOW + timedelta(minutes=10),
            kind="CALENDAR",
            impact="high",
            symbols=["MACRO", "USD"],
            dedup_key="cpi-test",
        )
    )
    db.commit()
    assert not P.gate(db, u, "XAUUSD", NOW)[0]
    assert P.gate(db, u, "EURGBP", NOW)[0]
    assert P.gate(db, u, "XAUUSD", NOW + timedelta(minutes=40))[0]


def test_disabled_never_blocks(db):
    u = _user(db, enabled=False)
    for _ in range(5):
        _trade(db, u, -1.0, risk=2.0)
    assert P.status(db, u, None, NOW)["allowed"]


def test_size_line_uses_rule_risk(db):
    u = _user(db, risk_pct=0.5)
    assert P.size_line(u, "EURUSD", "fx", 1.1000, 1.0980) == ""  # EUR account, no EUR/USD rate: say nothing
    line = P.size_line(u, "EURUSD", "fx", 1.1000, 1.0980, eur_usd=1.10)
    assert "rizik 0.5 % = 50" in line and "lot" in line


def test_api_get_and_put(client):
    d = client.get("/api/trading/prop").json()
    assert d["rules"]["daily_loss_pct"] == 4.0 and d["allowed"] and d["enabled"] is False  # off by default
    assert client.put("/api/trading/prop", json={"enabled": True}).json()["enabled"] is True
    d = client.put("/api/trading/prop", json={"daily_loss_pct": 3, "news_min": 30}).json()
    assert d["rules"]["daily_loss_pct"] == 3.0 and d["rules"]["news_min"] == 30
    assert client.put("/api/trading/prop", json={"start": "nije-datum"}).status_code == 422


def test_signal_sources_switch_off_shared_strategy_pushes(client, db):
    from app.models import User
    from app.services import notifier as NT

    d = client.get("/api/trading/signal-sources").json()
    keys = {x["key"]: x["enabled"] for x in d["items"]}
    assert keys == {
        "TRADING": False,
        "CRYPTO_TREND": True,
        "TREND_H4": True,
        "RSI2_INDEX": True,
        "ORB5": True,
        "PORTFELJ217": True,
        **{
            k: False
            for k in (
                "ICT_FVG",
                "ICT_FVG_CE",
                "ICT_OTE",
                "ICT_OB",
                "ICT_BREAKER",
                "ICT_UNICORN",
                "ICT_IFVG",
                "ICT_TURTLE",
                "ICT_SB",
            )
        },
        "DVOL_STRETCH": True,
        "SUPERTREND_1H": True,
        "TSMOM_WEEKLY": True,
        "INDEX_VRP": True,
        "NIGHT_HUNT": True,
        "COUNCIL": False,
        "QT": False,
        "NEWS": True,
        "NEWS_ALL": False,
        "news_desk": False,
        "CARRY": True,
        "HUNT": True,
        "TREND": True,
    }
    r = client.put("/api/trading/signal-sources", json={"sources": {"TRADING": True}})
    assert r.status_code == 200
    assert {x["key"]: x["enabled"] for x in r.json()["items"]}["TRADING"] is True
    r = client.put("/api/trading/signal-sources", json={"sources": {"TRADING": False}})
    assert {x["key"]: x["enabled"] for x in r.json()["items"]}["TRADING"] is False
    assert client.put("/api/trading/signal-sources", json={"sources": {"NEPOSTOJI": True}}).status_code == 422
    db.expire_all()
    u = db.query(User).first()
    assert NT.notify(db, u, "TRADING", "EURUSD", "x", dedup_key="t1") == "suppressed"
    assert NT.source_enabled(u, "TRADING") is False and NT.source_enabled(u, "CRYPTO_TREND") is True
