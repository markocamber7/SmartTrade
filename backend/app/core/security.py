"""Token authentication (single user in v1, multi-user schema)."""

from __future__ import annotations

import hashlib
import hmac

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.models import User


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def ensure_default_user(db: Session) -> User:
    """Create (or re-key) the single v1 user from API_TOKEN."""
    s = get_settings()
    th = hash_token(s.api_token)
    user = db.scalar(select(User).order_by(User.id).limit(1))
    if user is None:
        user = User(
            name=s.user_display_name,
            token_hash=th,
            timezone=s.timezone,
            quiet_start=s.quiet_hours_start,
            quiet_end=s.quiet_hours_end,
            push_max_per_hour=s.push_max_per_hour,
            is_admin=True,
        )
        db.add(user)
        db.commit()
    else:
        changed = False
        if not hmac.compare_digest(user.token_hash, th):
            user.token_hash = th
            changed = True
        if not user.is_admin or not user.active:  # the API_TOKEN owner is always an active admin
            user.is_admin, user.active = True, True
            changed = True
        if changed:
            db.commit()
    return user


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nedostaje token")
    token = authorization.split(" ", 1)[1].strip()
    user = db.scalar(select(User).where(User.token_hash == hash_token(token)))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Neispravan token")
    if not user.active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Račun je deaktiviran")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Samo administrator")
    return user
