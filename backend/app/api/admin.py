"""Admin: the owner adds a few users by hand (no public registration). Tokens are shown once and stored hashed."""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import admin_user, audit, hash_token
from app.models import AuditLog, ManualTrade, User, UserStrategy

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    is_admin: bool = False


class UserPatch(BaseModel):
    active: bool | None = None
    is_admin: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=100)


def _row(db: Session, u: User) -> dict:
    n_str = db.scalar(select(func.count()).select_from(UserStrategy).where(UserStrategy.user_id == u.id)) or 0
    n_tr = db.scalar(select(func.count()).select_from(ManualTrade).where(ManualTrade.user_id == u.id)) or 0
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "plan": u.plan,
        "is_admin": u.is_admin,
        "active": u.active,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "strategies": n_str,
        "trades": n_tr,
    }


def _new_token() -> str:
    return "st_" + secrets.token_urlsafe(32)


@router.get("/users")
def users(_: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    return {"users": [_row(db, u) for u in db.scalars(select(User).order_by(User.id))]}


@router.post("/users")
def create(body: UserIn, me: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    token = _new_token()
    u = User(
        name=body.name.strip(),
        token_hash=hash_token(token),
        timezone=me.timezone,
        is_admin=body.is_admin,
        active=True,
    )
    db.add(u)
    db.commit()
    audit(db, me, "korisnik_dodan", {"id": u.id, "ime": u.name, "admin": u.is_admin})
    return {
        "user": _row(db, u),
        "token": token,
        "note": "Token se prikazuje samo sada. Pošalji ga osobi sigurnim kanalom; ona ga upisuje pri prijavi.",
    }


@router.patch("/users/{uid}")
def patch(uid: int, body: UserPatch, me: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    u = db.get(User, uid)
    if u is None:
        raise HTTPException(404)
    if u.id == me.id and (body.active is False or body.is_admin is False):
        raise HTTPException(400, "Ne možeš deaktivirati ni ukloniti admin prava sam sebi.")
    if body.active is not None:
        u.active = body.active
    if body.is_admin is not None:
        u.is_admin = body.is_admin
    if body.name is not None:
        u.name = body.name.strip()
    db.commit()
    audit(db, me, "korisnik_promijenjen", {"id": u.id, **body.model_dump(exclude_none=True)})
    return _row(db, u)


@router.post("/users/{uid}/token")
def rotate(uid: int, me: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    u = db.get(User, uid)
    if u is None:
        raise HTTPException(404)
    if u.id == me.id:
        raise HTTPException(400, "Svoj token mijenjaš u .env (API_TOKEN).")
    token = _new_token()
    u.token_hash = hash_token(token)
    db.commit()
    audit(db, me, "novi_token", {"id": u.id, "ime": u.name})
    return {"user": _row(db, u), "token": token, "note": "Stari token više ne vrijedi. Novi se prikazuje samo sada."}


@router.delete("/users/{uid}")
def delete(uid: int, me: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    u = db.get(User, uid)
    if u is None:
        raise HTTPException(404)
    if u.id == me.id:
        raise HTTPException(400, "Ne možeš obrisati sam sebe.")
    name = u.name
    db.delete(u)
    db.commit()
    audit(db, me, "korisnik_obrisan", {"id": uid, "ime": name})
    return {"deleted": uid}


@router.get("/audit")
def audit_log(limit: int = 100, _: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    names = {u.id: u.name for u in db.scalars(select(User))}
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 500))).all()
    return {
        "items": [
            {
                "id": r.id,
                "at": r.created_at.isoformat() if r.created_at else None,
                "user": names.get(r.user_id or 0),
                "action": r.action,
                "detail": r.detail,
                "ip": r.ip,
            }
            for r in rows
        ]
    }
