"""Notification channels: the user picks push (mobile / computer) and/or e-mail per group."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.core.config import get_settings
from app.models import Favorite, NotificationLog, Position, ScanResult
from app.services import notifier
from app.services.news import ingest, push_news
from app.services.notifier import group_of, notify, prefs_of
from tests.test_news_push import news, sent, user, vapid  # noqa: F401  (fixtures)


@pytest.fixture()
def mails(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "smtp.example")
    monkeypatch.setattr(s, "smtp_from", "SmartTrade <noreply@example>")
    monkeypatch.setattr(s, "public_url", "https://moj.example")
    calls: list[tuple[str, str, str]] = []
    notifier.set_mailer(lambda to, subj, text: calls.append((to, subj, text)))
    yield calls
    notifier.set_mailer(notifier.smtp_mailer)


def _set(db, user, **groups):  # noqa: F811
    user.notify_prefs = {g: v for g, v in groups.items()}
    db.commit()


def test_groups():
    assert group_of("BIG_NEWS") == "news" and group_of("NEWS") == "news" and group_of("CALENDAR") == "news"
    assert group_of("INVEST_VIEW") == "invest" and group_of("TREND") == "invest" and group_of("DCA") == "invest"
    assert group_of("TRADING") == "signals" and group_of("MY_STRATEGY") == "signals"
    assert group_of("SUSTAV") == "system"


def test_default_push_and_registration_email(db, user, sent, mails):  # noqa: F811
    assert prefs_of(user)["news"] == {"push": True, "email": True}
    assert prefs_of(user)["system"] == {"push": True, "email": False}
    user.email = "ana@example.com"  # the address the account was registered with
    db.commit()
    assert notify(db, user, "BIG_NEWS", "Velika vijest", "tekst", dedup_key="a") == "sent"
    assert len(sent) == 1 and [m[0] for m in mails] == ["ana@example.com"]
    assert db.query(NotificationLog).filter_by(dedup_key="a").one().reason == "push, e-mail"


def test_email_main_switch_off(db, user, sent, mails):  # noqa: F811
    user.email = "ana@example.com"
    user.notify_prefs = {"email_on": False}
    db.commit()
    assert notify(db, user, "MY_STRATEGY", "Signal", "x", dedup_key="m1") == "sent"
    assert len(sent) == 1 and mails == []
    _set(db, user, email_on=False, news={"push": False, "email": True})
    assert notify(db, user, "NEWS", "Vijest", "x", dedup_key="m2") == "suppressed"
    assert mails == []


def test_no_smtp_yet_push_alone_without_note(db, user, sent):  # noqa: F811
    user.email = "ana@example.com"
    db.commit()
    assert notify(db, user, "BIG_NEWS", "Velika vijest", "tekst", dedup_key="n1") == "sent"
    assert db.query(NotificationLog).filter_by(dedup_key="n1").one().reason == "push"


def test_email_channel(db, user, sent, mails):  # noqa: F811
    user.email = "ana@example.com"
    _set(db, user, invest={"push": False, "email": True})
    assert notify(db, user, "INVEST_VIEW", "NVDA: PRODAJ", "Ocjena: DRŽI → PRODAJ", url="/x", dedup_key="b") == "sent"
    assert sent == [] and len(mails) == 1
    to, subj, text = mails[0]
    assert to == "ana@example.com" and subj == "SmartTrade: NVDA: PRODAJ"
    assert "https://moj.example/x" in text and "nije financijski savjet" in text
    log = db.query(NotificationLog).filter_by(dedup_key="b").one()
    assert log.status == "sent" and log.reason == "e-mail"


def test_both_channels_and_switched_off_group(db, user, sent, mails):  # noqa: F811
    user.email = "ana@example.com"
    _set(db, user, signals={"push": True, "email": True}, news={"push": False, "email": False})
    assert notify(db, user, "MY_STRATEGY", "Signal", "x", dedup_key="c") == "sent"
    assert len(sent) == 1 and len(mails) == 1
    assert notify(db, user, "NEWS", "Vijest", "x", dedup_key="d") == "suppressed"
    assert "Važne vijesti" in db.query(NotificationLog).filter_by(dedup_key="d").one().reason


def test_quiet_hours_stop_push_not_email(db, user, sent, mails):  # noqa: F811
    user.email, user.quiet_start, user.quiet_end = "ana@example.com", 0, 23
    _set(db, user, news={"push": True, "email": True})
    now = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
    assert notify(db, user, "NEWS", "Vijest", "x", dedup_key="e", now=now) == "sent"
    assert sent == [] and len(mails) == 1


def test_email_without_server_or_address(db, user, sent):  # noqa: F811
    _set(db, user, news={"push": False, "email": True})
    assert notify(db, user, "NEWS", "Vijest", "x", dedup_key="f") == "suppressed"
    assert "SMTP" in db.query(NotificationLog).filter_by(dedup_key="f").one().reason


def test_failing_mail_server_is_logged(db, user, sent, mails):  # noqa: F811
    def boom(*_):
        raise OSError("refused")

    notifier.set_mailer(boom)
    user.email = "ana@example.com"
    _set(db, user, news={"push": False, "email": True})
    assert notify(db, user, "NEWS", "Vijest", "x", dedup_key="g") == "failed"


def test_stock_news_says_what_it_means_and_the_view(db, user, sent):  # noqa: F811
    db.add(Position(user_id=user.id, symbol="NVDA", quantity=3, avg_price=100))
    db.add(
        ScanResult(
            symbol="NVDA",
            verdict="SELL",
            technical_score=31,
            fundamental_score=45,
            agreement="x",
            payload={},
            is_demo=False,
        )
    )
    db.commit()
    items = ingest(db, [news("Nvidia cuts guidance as sales fall", ["NVDA"], kind="BIG_NEWS", impact="high")])
    assert push_news(db, user, items, set()) == 1  # held, not even a favourite
    p = sent[0]
    assert p["title"].startswith("NVDA · VAŽNA VIJEST: Nvidia cuts guidance")
    assert "Ocjena ulaganja: PRODAJ (tehnika 31/100, fundamenti 45/100) · imaš u portfelju" in p["body"]
    assert p["url"] == "/fundamentalna?s=NVDA"


def test_view_change_push_for_followed(db, user, sent):  # noqa: F811
    from app.services.scanner import push_view_changes

    db.add(Favorite(user_id=user.id, symbol="NVDA"))
    db.commit()
    res = [
        {
            "symbol": "NVDA",
            "verdict": "BUY",
            "is_demo": False,
            "technical": {"score": 78},
            "fundamental": {"score": 72},
        },
        {
            "symbol": "AAPL",
            "verdict": "SELL",
            "is_demo": False,
            "technical": {"score": 20},
            "fundamental": {"score": 40},
        },
    ]
    assert push_view_changes(db, [user], res, {"NVDA": "HOLD", "AAPL": "HOLD"}) == 1  # AAPL is not followed
    assert sent[0]["title"] == "NVDA: KUPI" and "DRŽI → KUPI" in sent[0]["body"]
    assert push_view_changes(db, [user], res, {"NVDA": "BUY"}) == 0  # no change, no push


def test_prefs_api(client):
    r = client.get("/api/settings/notify-prefs").json()
    assert [g["key"] for g in r["groups"]] == ["signals", "invest", "news", "system"]
    assert r["prefs"]["invest"] == {"push": True, "email": True} and r["channels"]["email"]["ready"] is False
    assert r["email_on"] is True
    r = client.put("/api/settings/notify-prefs", json={"prefs": {"invest": {"push": False, "email": False}}}).json()
    assert r["prefs"]["invest"] == {"push": False, "email": False}
    assert r["prefs"]["news"] == {"push": True, "email": True}
    r = client.put("/api/settings/notify-prefs", json={"email_on": False}).json()
    assert r["email_on"] is False and r["prefs"]["invest"] == {"push": False, "email": False}  # groups kept
    r = client.put("/api/settings/notify-prefs", json={"email_on": True}).json()
    assert r["email_on"] is True
