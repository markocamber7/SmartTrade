import base64
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.config import get_settings
from app.core.security import ensure_default_user
from app.models import Favorite, NotificationLog, PushSubscription
from app.services import notifier
from app.services.catalog import seed_instruments
from app.services.news import dedup_key, ingest, is_push_relevant, jaccard, push_news
from app.services.notifier import in_quiet_hours, notify
from app.services.providers.base import NewsDTO


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


@pytest.fixture()
def user(db):
    seed_instruments(db)
    u = ensure_default_user(db)
    u.quiet_start, u.quiet_end = 0, 0  # disable quiet hours unless a test sets them
    db.commit()
    return u


@pytest.fixture()
def vapid(monkeypatch):
    k = ec.generate_private_key(ec.SECP256R1())
    s = get_settings()
    monkeypatch.setattr(s, "vapid_private_key", b64(k.private_numbers().private_value.to_bytes(32, "big")))
    monkeypatch.setattr(
        s,
        "vapid_public_key",
        b64(
            k.public_key().public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
            )
        ),
    )


@pytest.fixture()
def sent(monkeypatch, db, user, vapid):
    calls = []
    notifier.set_sender(lambda sub, payload: calls.append(payload))
    db.add(PushSubscription(user_id=user.id, endpoint="https://push.example/1", p256dh="x", auth="y"))
    db.commit()
    yield calls
    notifier.set_sender(notifier.webpush_sender)


def news(title, symbols=(), kind="NEWS", impact="low", when=None):
    return NewsDTO(
        title=title,
        url="https://x",
        source="T",
        published_at=when or datetime.now(UTC),
        kind=kind,
        impact=impact,
        symbols=list(symbols),
    )


def test_dedup_exact_and_near(db, user):
    a = news("Apple beats estimates as iPhone sales jump - Reuters")
    b = news("Apple beats estimates as iPhone sales jump")  # same after normalization
    c = news("Apple beats estimates as iPhone sales jump strongly")  # near duplicate
    d = news("Oil falls on demand worries")
    assert dedup_key(a.title) == dedup_key(b.title)
    assert jaccard(a.title, c.title) >= 0.8
    new = ingest(db, [a, b, c, d])
    assert [n.title for n in new] == [a.title, d.title]
    assert ingest(db, [a]) == []  # second run: nothing new


def test_symbol_tagging_and_big_news(db, user):
    [n] = ingest(db, [news("Fed announces interest rate decision", symbols=["MACRO"])])
    assert n.kind == "BIG_NEWS" and n.impact == "high"
    [m] = ingest(db, [news("Apple unveils new chip")])
    assert "AAPL" in m.symbols


def test_relevance_rules(db, user):
    [fav] = ingest(db, [news("Nvidia shares rise", symbols=["NVDA"])])
    [macro] = ingest(db, [news("FOMC monetary policy statement", symbols=["MACRO"])])
    [other] = ingest(db, [news("Small cap company news")])
    favs = {"NVDA"}
    assert is_push_relevant(fav, favs)[0]
    assert is_push_relevant(macro, favs)[0]
    assert not is_push_relevant(other, favs)[0]


def test_push_only_relevant(db, user, sent):
    db.add(Favorite(user_id=user.id, symbol="NVDA"))
    db.commit()
    items = ingest(db, [news("Nvidia shares rise", ["NVDA"]), news("Unrelated story about trains")])
    assert push_news(db, user, items, {"NVDA"}) == 1
    assert len(sent) == 1 and "nije financijski savjet" in sent[0]["body"]


def test_hourly_cap(db, user, sent):
    user.push_max_per_hour = 2
    db.commit()
    res = [notify(db, user, "NEWS", f"t{i}", "b", dedup_key=f"k{i}") for i in range(4)]
    assert res == ["sent", "sent", "suppressed", "suppressed"]
    later = datetime.now(UTC) + timedelta(hours=1, minutes=1)
    assert notify(db, user, "NEWS", "t9", "b", dedup_key="k9", now=later) == "sent"


def test_duplicate_not_sent_twice(db, user, sent):
    assert notify(db, user, "NEWS", "x", "b", dedup_key="same") == "sent"
    assert notify(db, user, "NEWS", "x", "b", dedup_key="same") == "duplicate"
    assert len(sent) == 1


def test_quiet_hours(db, user, sent):
    user.quiet_start, user.quiet_end, user.timezone = 22, 7, "Europe/Zagreb"
    db.commit()
    night = datetime(2025, 1, 15, 23, 30, tzinfo=UTC)  # 00:30 in Zagreb
    day = datetime(2025, 1, 15, 10, 0, tzinfo=UTC)
    assert in_quiet_hours(user, night) and not in_quiet_hours(user, day)
    assert notify(db, user, "NEWS", "n", "b", dedup_key="n", now=night) == "suppressed"
    log = db.query(NotificationLog).filter_by(dedup_key="n").one()
    assert log.reason == "tihi sati"
    assert notify(db, user, "NEWS", "d", "b", dedup_key="d", now=day) == "sent"


def test_no_vapid_keys_is_logged_not_crashing(db, user):
    assert notify(db, user, "NEWS", "x", "b", dedup_key="nv") == "suppressed"


def test_real_webpush_encryption(db, user, vapid, monkeypatch):
    """Exercise pywebpush end to end (encryption + VAPID JWT); only the HTTP POST is intercepted."""
    client_key = ec.generate_private_key(ec.SECP256R1())
    p256dh = b64(
        client_key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
    )
    sub = PushSubscription(
        user_id=user.id,
        endpoint="https://fcm.googleapis.com/fcm/send/abc",
        p256dh=p256dh,
        auth=b64(b"0123456789abcdef"),
    )
    db.add(sub)
    db.commit()
    posted = {}

    class Resp:
        status_code = 201
        text = ""
        headers: dict = {}

    def fake_post(url, data=None, headers=None, timeout=None, **kw):
        posted.update(url=url, headers=headers, size=len(data))
        return Resp()

    monkeypatch.setattr("requests.post", fake_post)
    assert notify(db, user, "TEST", "hello", "body", dedup_key="real") == "sent"
    assert posted["url"].startswith("https://fcm.googleapis.com")
    assert posted["headers"]["Content-Encoding"] == "aes128gcm"
    assert "vapid" in posted["headers"]["Authorization"].lower()


def test_news_api(client):
    from app.core.db import session_factory
    from app.services.news import refresh_news_and_notify

    with session_factory()() as s:
        out = refresh_news_and_notify(s)
    assert out["new"] > 0
    items = client.get("/api/news").json()["items"]
    assert items and all(i["is_demo"] for i in items)
    assert {i["kind"] for i in items} <= {"BIG_NEWS", "CALENDAR", "NEWS", "MARKET"}
