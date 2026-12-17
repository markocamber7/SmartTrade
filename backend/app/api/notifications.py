from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import NewsItem, NotificationLog, PushSubscription, User
from app.services import vapid
from app.services.notifier import notify

router = APIRouter(prefix="/api")


@router.get("/news")
def list_news(
    kind: str | None = None,
    limit: int = 60,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.services.market import favorites_for
    from app.services.news import is_push_relevant

    q = select(NewsItem).order_by(NewsItem.published_at.desc()).limit(min(limit, 200))
    if kind:
        q = q.where(NewsItem.kind == kind)
    favs = favorites_for(db, user.id)
    rows = db.scalars(q).all()
    return {
        "items": [
            {
                "id": n.id,
                "kind": n.kind,
                "title": n.title,
                "summary": n.summary,
                "url": n.url,
                "source": n.source,
                "symbols": n.symbols,
                "impact": n.impact,
                "published_at": n.published_at.isoformat(),
                "is_demo": n.is_demo,
                "relevant": is_push_relevant(n, favs)[0],
            }
            for n in rows
        ]
    }


@router.get("/notifications/log")
def notification_log(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(NotificationLog)
        .where(NotificationLog.user_id == user.id)
        .order_by(NotificationLog.created_at.desc())
        .limit(50)
    ).all()
    return {
        "items": [
            {
                "title": r.title,
                "body": r.body,
                "category": r.category,
                "status": r.status,
                "reason": r.reason,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


class SubIn(BaseModel):
    endpoint: str = Field(max_length=1000)
    keys: dict[str, str]


@router.get("/push/vapid-public-key")
def vapid_key() -> dict:
    return {"key": vapid.keys()[0] or None}


@router.post("/push/subscribe")
def subscribe(sub: SubIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not sub.endpoint.startswith("https://"):
        raise HTTPException(400, "Neispravan endpoint")
    row = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == sub.endpoint))
    if row is None:
        row = PushSubscription(
            user_id=user.id,
            endpoint=sub.endpoint,
            p256dh=sub.keys.get("p256dh", ""),
            auth=sub.keys.get("auth", ""),
        )
        db.add(row)
    else:
        row.user_id, row.p256dh, row.auth = user.id, sub.keys.get("p256dh", ""), sub.keys.get("auth", "")
    db.commit()
    return {"ok": True}


@router.post("/push/unsubscribe")
def unsubscribe(sub: SubIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    row = db.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == sub.endpoint, PushSubscription.user_id == user.id)
    )
    if row:
        db.delete(row)
        db.commit()
    return {"ok": True}


@router.post("/push/test")
def push_test(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from datetime import UTC, datetime

    status = notify(
        db,
        user,
        "TEST",
        "SmartTrade test",
        "Push obavijesti rade.",
        "/obavijesti",
        dedup_key=f"test:{datetime.now(UTC).isoformat()}",
    )
    return {"status": status}


class NotifSettings(BaseModel):
    quiet_start: int = Field(ge=0, le=23)
    quiet_end: int = Field(ge=0, le=23)
    push_max_per_hour: int = Field(ge=0, le=30)


@router.put("/settings/notifications")
def update_settings(body: NotifSettings, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    user.quiet_start, user.quiet_end, user.push_max_per_hour = (
        body.quiet_start,
        body.quiet_end,
        body.push_max_per_hour,
    )
    db.merge(user)
    db.commit()
    return body.model_dump()


class PrefsIn(BaseModel):
    prefs: dict[str, dict[str, bool]] | None = None
    email_on: bool | None = None


def _prefs_out(db: Session, user: User) -> dict:
    from app.services.notifier import GROUPS, email_on, email_ready, prefs_of

    devices = len(list(db.scalars(select(PushSubscription.id).where(PushSubscription.user_id == user.id))))
    return {
        "groups": [{"key": k, **v} for k, v in GROUPS.items()],
        "prefs": prefs_of(user),
        "email_on": email_on(user),
        "channels": {
            "push": {
                "ready": vapid.ready(),
                "devices": devices,
                "note": "Mobitel i računalo: uključi push na svakom uređaju (gumb ispod).",
            },
            "email": {
                "ready": email_ready(),
                "address": user.email,
                "note": None
                if email_ready() and user.email
                else (
                    "Server još nema postavljen e-mail (SMTP u .env)."
                    if not email_ready()
                    else "Postavi e-mail u Račun → Moj račun → Profil."
                ),
            },
        },
    }


@router.get("/settings/notify-prefs")
def get_prefs(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _prefs_out(db, user)


@router.put("/settings/notify-prefs")
def put_prefs(body: PrefsIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services.notifier import CHANNELS, GROUPS, email_on, prefs_of

    cur = prefs_of(user)
    given = body.prefs or {}
    new: dict = {g: {c: bool((given.get(g) or {}).get(c, cur[g][c])) for c in CHANNELS} for g in GROUPS}
    new["email_on"] = email_on(user) if body.email_on is None else body.email_on
    user.notify_prefs = new
    db.commit()
    return _prefs_out(db, user)
