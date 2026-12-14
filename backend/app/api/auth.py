"""Self-service accounts: register and log in with email + password. Signals only; no broker connection, no payments.

Plans exist on the account (``free`` by default) but nothing is gated or charged yet."""

from __future__ import annotations

import re
import secrets
import threading
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import (
    audit,
    current_user,
    hash_password,
    hash_token,
    login_failed,
    login_guard,
    new_session,
    verify_password,
)
from app.models import AuthSession, User

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
MIN_PASSWORD = 8
SIGNUPS_PER_IP_HOUR = 5  # against scripted mass sign-ups
_signups: dict[str, list[float]] = {}
_lock = threading.Lock()


def _signup_allowed(ip: str, now: float) -> bool:
    with _lock:
        q = [t for t in _signups.get(ip, []) if t > now - 3600]
        if len(q) >= SIGNUPS_PER_IP_HOUR:
            _signups[ip] = q
            return False
        q.append(now)
        _signups[ip] = q
        return True


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=200)


class CredentialsIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    current_password: str | None = Field(default=None, max_length=200)


def _email(raw: str) -> str:
    e = raw.strip().lower()
    if not EMAIL_RE.match(e):
        raise HTTPException(422, "Upiši ispravnu e-mail adresu.")
    return e


def _check_password(pw: str) -> None:
    if len(pw) < MIN_PASSWORD:
        raise HTTPException(422, f"Lozinka mora imati barem {MIN_PASSWORD} znakova.")
    if pw.isdigit() or pw.lower() in {"password", "lozinka1", "12345678", "qwertzui", "qwertyui"}:
        raise HTTPException(422, "Lozinka je prelagana. Dodaj slova i brojke.")


def account(user: User) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "plan": user.plan, "is_admin": user.is_admin}


@router.get("/config")
def config() -> dict:
    """Public: may a visitor create an account on this install?"""
    return {"signup": get_settings().allow_signup, "min_password": MIN_PASSWORD}


@router.post("/register")
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)) -> dict:
    if not get_settings().allow_signup:
        raise HTTPException(403, "Registracija je isključena. Račun ti može otvoriti administrator.")
    ip, now = login_guard(request)
    email = _email(body.email)
    _check_password(body.password)
    if not _signup_allowed(ip, time.time()):
        raise HTTPException(429, "Previše novih računa s ove adrese. Pokušaj ponovno za sat vremena.")
    if db.scalar(select(func.count()).select_from(User).where(User.email == email)):
        login_failed(db, ip, now, "register:" + email)
        raise HTTPException(409, "Račun s tom e-mail adresom već postoji. Prijavi se.")
    first = db.scalar(select(User).order_by(User.id).limit(1))
    user = User(
        name=body.name.strip(),
        email=email,
        password_hash=hash_password(body.password),
        token_hash=hash_token("unused_" + secrets.token_urlsafe(32)),  # login is by session, never by this token
        timezone=first.timezone if first else "Europe/Zagreb",
        plan="free",
        is_admin=False,
        active=True,
    )
    db.add(user)
    db.commit()
    audit(db, user, "racun_otvoren", {"email": email}, ip)
    return {"token": new_session(db, user), "user": account(user)}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)) -> dict:
    ip, now = login_guard(request)
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(body.password, user.password_hash):
        login_failed(db, ip, now, email + ":" + body.password)
        raise HTTPException(401, "Pogrešan e-mail ili lozinka.")
    if not user.active:
        raise HTTPException(403, "Račun je deaktiviran")
    audit(db, user, "prijava", {}, ip)
    return {"token": new_session(db, user), "user": account(user)}


@router.post("/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> dict:
    token = authorization.split(" ", 1)[1].strip() if authorization and " " in authorization else ""
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return account(user)


@router.post("/credentials")
def credentials(
    body: CredentialsIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """Set (or change) this account's email + password, e.g. so the owner can log in on a phone without the token."""
    ip, now = login_guard(request)
    if user.password_hash and not verify_password(body.current_password or "", user.password_hash):
        login_failed(db, ip, now, f"cred:{user.id}:{body.current_password}")
        raise HTTPException(403, "Trenutna lozinka nije točna.")
    email = _email(body.email)
    _check_password(body.password)
    other = db.scalar(select(User).where(User.email == email, User.id != user.id))
    if other is not None:
        raise HTTPException(409, "Ta e-mail adresa je već zauzeta.")
    user.email, user.password_hash = email, hash_password(body.password)
    db.commit()
    audit(db, user, "lozinka_postavljena", {"email": email}, ip)
    return {"ok": True, "user": account(user)}
