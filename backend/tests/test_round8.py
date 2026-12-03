"""Round 8: alerts drawn on the chart, journal linked to signals, weekly report, calendar reminders, volume."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.services import drawing_alerts as DA


@pytest.fixture()
def sent(monkeypatch):
    import app.services.notifier as N

    out: list[tuple[str, str, str]] = []

    def fake(db, u, category, title, body, url="/", dedup_key="", now=None):
        out.append((category, title, dedup_key))
        return "sent"

    import app.services.news as NW

    monkeypatch.setattr(N, "notify", fake)
    monkeypatch.setattr(NW, "notify", fake)
    return out


def test_level_of_each_drawing():
    hl = {"type": "hline", "p1": {"time": 0, "price": 10}}
    ln = {"type": "line", "p1": {"time": 0, "price": 10}, "p2": {"time": 100, "price": 20}}
    rc = {"type": "rect", "p1": {"time": 0, "price": 12}, "p2": {"time": 50, "price": 8}}
    assert DA.level_at(hl, 999) == (10, 10)
    assert DA.level_at(ln, 200) == (30, 30)  # extended to now
    assert DA.level_at(rc, 999) == (8, 12)
    assert DA.side_of(13, (8, 12)) == "iznad" and DA.side_of(9, (8, 12)) == "unutra"
    assert DA.level_at({"type": "line", "p1": {"time": 5, "price": 1}, "p2": {"time": 5, "price": 2}}, 9) is None


def test_drawing_alert_fires_once_on_cross(db, sent):
    from app.core.security import ensure_default_user
    from app.models import ChartDrawing

    u = ensure_default_user(db)
    row = ChartDrawing(
        user_id=u.id,
        symbol="EURUSD",
        data=[
            {"id": "a", "type": "hline", "p1": {"time": 0, "price": 1.10}, "alert": True},
            {"id": "b", "type": "hline", "p1": {"time": 0, "price": 1.50}},  # no alert
        ],
    )
    db.add(row)
    db.commit()
    price = {"v": 1.09}
    run = lambda: DA.check(db, price_of=lambda s: price["v"])  # noqa: E731
    assert run()["fired"] == 0  # first look only arms
    assert run()["fired"] == 0
    price["v"] = 1.11
    assert run()["fired"] == 1
    assert sent and "probila" in sent[0][1] and sent[0][0] == "price_alert"
    db.refresh(row)
    d = row.data[0]
    assert d["alert"] is False and d["alerted_price"] == 1.11
    price["v"] = 1.05
    assert run()["fired"] == 0  # one-shot


def test_zone_fires_on_entry(db, sent):
    from app.core.security import ensure_default_user
    from app.models import ChartDrawing

    u = ensure_default_user(db)
    db.add(
        ChartDrawing(
            user_id=u.id,
            symbol="XAUUSD",
            data=[
                {
                    "id": "z",
                    "type": "rect",
                    "p1": {"time": 0, "price": 2000},
                    "p2": {"time": 9, "price": 1990},
                    "alert": True,
                }
            ],
        )
    )
    db.commit()
    p = {"v": 2010.0}
    DA.check(db, price_of=lambda s: p["v"])
    p["v"] = 2005.0
    assert DA.check(db, price_of=lambda s: p["v"])["fired"] == 0  # still above
    p["v"] = 1995.0
    assert DA.check(db, price_of=lambda s: p["v"])["fired"] == 1 and "ušla u zonu" in sent[-1][1]


def test_saving_stale_drawings_keeps_fired_alert_off(client, db):
    fired = {
        "id": "a",
        "type": "hline",
        "p1": {"time": 0, "price": 1},
        "alert": False,
        "alerted_at": "2026-12-01T00:00:00Z",
    }
    client.put("/api/desk/drawings/EURUSD", json={"data": [fired]})
    stale = {"id": "a", "type": "hline", "p1": {"time": 0, "price": 1}, "alert": True}
    got = client.put("/api/desk/drawings/EURUSD", json={"data": [stale]}).json()["data"][0]
    assert got["alert"] is False and got["alerted_at"]
    got = client.put("/api/desk/drawings/EURUSD", json={"data": [{**stale, "rearm": True}]}).json()["data"][0]
    assert got["alert"] is True and "alerted_at" not in got and "rearm" not in got


def _signals(db, uid=None):
    from app.models import TradeSignal

    rows = [
        TradeSignal(
            key=f"j{k}", strategy="x", symbol="BTCUSDT", direction="long", phase="closed", result_r=r, user_id=uid
        )
        for k, r in enumerate([2.0, -1.0, 2.0, -1.0])
    ]
    db.add_all(rows)
    db.commit()
    return [r.id for r in rows]


def test_journal_decisions_and_discipline(client, db):
    ids = _signals(db)
    assert client.put(f"/api/trading/signals/{ids[0]}/decision", json={"decision": "usao"}).status_code == 200
    client.put(f"/api/trading/signals/{ids[1]}/decision", json={"decision": "usao", "result_r": -1.5})
    client.put(
        f"/api/trading/signals/{ids[2]}/decision",
        json={"decision": "preskocio", "reason": "bojao sam se", "tags": ["strah"]},
    )
    assert client.put(f"/api/trading/signals/{ids[3]}/decision", json={"decision": "krivo"}).status_code == 422
    items = {x["id"]: x for x in client.get("/api/trading/signals").json()["items"]}
    assert items[ids[2]]["decision"]["reason"] == "bojao sam se" and items[ids[3]]["decision"] is None
    d = client.get("/api/trading/discipline").json()
    assert d["counts"] == {"usao": 2, "preskocio": 1, "propustio": 0} and d["undecided"] == 1
    assert d["mean_r_taken"] == pytest.approx(0.25)  # 2.0 and own -1.5
    assert d["mean_r_skipped"] == 2.0 and d["mean_r_all"] == 0.5
    assert d["top_reasons"] == [{"tag": "strah", "n": 1}] and "Premalo" in d["verdict"]
    assert client.delete(f"/api/trading/signals/{ids[0]}/decision").json()["ok"]
    assert client.get("/api/trading/discipline").json()["counts"]["usao"] == 1


def test_journal_hides_other_users_signals(client, db):
    from app.models import User

    other = User(name="Ana", token_hash="hx")
    db.add(other)
    db.commit()
    ids = _signals(db, uid=other.id)
    assert client.put(f"/api/trading/signals/{ids[0]}/decision", json={"decision": "usao"}).status_code == 404


def test_weekly_report(client, db, sent):
    from app.services import weekly

    _signals(db)
    w = client.get("/api/trading/weekly").json()
    assert w["signals"] == 4 and w["closed"] == 4 and w["sum_r"] == 2.0
    assert w["title"].startswith("Tjedni izvještaj: 4 signala") and "Sljedeće:" in w["body"]
    assert "prvu strategiju" in w["next_step"]
    res = weekly.job(db)
    assert res["sent"] == 1 and sent[-1][0] == "TJEDNI" and sent[-1][2].startswith("weekly:")


def test_calendar_15_minute_reminder_and_upcoming(client, db, sent):
    from app.models import NewsItem
    from app.services.news import calendar_reminders

    now = datetime.now(UTC)
    db.add_all(
        [
            NewsItem(
                dedup_key="c1",
                kind="CALENDAR",
                title="USD CPI",
                source="calendar",
                symbols=["MACRO"],
                impact="high",
                published_at=now + timedelta(minutes=12),
            ),
            NewsItem(
                dedup_key="c2",
                kind="CALENDAR",
                title="USD NFP",
                source="calendar",
                symbols=["MACRO"],
                impact="high",
                published_at=now + timedelta(hours=5),
            ),
        ]
    )
    db.commit()
    client.get("/api/me")  # creates the default user
    assert calendar_reminders(db) == 1
    assert sent[-1][2] == "cal15:c1" and "za 1" in sent[-1][1]
    items = client.get("/api/trading/calendar/next").json()["items"]
    assert [i["title"] for i in items] == ["USD CPI", "USD NFP"] and items[0]["pushed"] is True


def test_chart_candles_have_volume(client):
    d = client.get("/api/desk/chart/BTCUSDT", params={"tf": "H1"}).json()
    assert d["candles"] and "volume" in d["candles"][0]
