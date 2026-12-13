"""Token authentication (single user in v1, multi-user schema)."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import threading
import time

from fastapi import Depends, Header, HTTPException, Request, status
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


# ------------------------------------------------------------------ brute-force protection
FAIL_LIMIT = 20  # DIFFERENT wrong tokens per IP ...
FAIL_WINDOW = 600  # ... within 10 minutes
BLOCK_SECONDS = 900  # → that IP is blocked for 15 minutes
# ip -> {hash of wrong token: last seen}. A browser with one stale token fires many requests at once; that is one
# wrong guess, not twenty, so only distinct tokens count towards the block.
_fails: dict[str, dict[str, float]] = {}
_blocked: dict[str, float] = {}
_lock = threading.Lock()


def client_ip(request: Request | None) -> str:
    """Real client IP. Behind our own proxy (private address) the proxy appends the client to X-Forwarded-For, so the
    LAST entry is the one it added (earlier entries can be forged by the client)."""
    if request is None or request.client is None:
        return "?"
    host = request.client.host
    fwd = request.headers.get("x-forwarded-for")
    try:
        private = ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback
    except ValueError:
        private = False
    if fwd and private:
        return fwd.split(",")[-1].strip()[:64]
    return host


def _is_blocked(ip: str, now: float) -> bool:
    with _lock:
        until = _blocked.get(ip)
        if until and until > now:
            return True
        _blocked.pop(ip, None)
        return False


def _fail(ip: str, token_hash: str, now: float, db: Session) -> None:
    with _lock:
        q = _fails.setdefault(ip, {})
        q[token_hash] = now
        for k in [k for k, t in q.items() if t < now - FAIL_WINDOW]:
            del q[k]
        block = len(q) >= FAIL_LIMIT
        if block:
            _blocked[ip] = now + BLOCK_SECONDS
            q.clear()
    if block:
        audit(db, None, "prijava_blokirana", {"pokušaja": FAIL_LIMIT, "minuta": BLOCK_SECONDS // 60}, ip)


def audit(db: Session, user: User | None, action: str, detail: dict | None = None, ip: str | None = None) -> None:
    from app.models import AuditLog

    try:
        db.add(AuditLog(user_id=user.id if user else None, action=action, detail=detail or {}, ip=ip))
        db.commit()
    except Exception:  # noqa: BLE001 - logging must never break the request
        db.rollback()


def current_user(
    request: Request, authorization: str | None = Header(default=None), db: Session = Depends(get_db)
) -> User:
    token = authorization.split(" ", 1)[1].strip() if authorization and " " in authorization else ""
    if not authorization or not authorization.lower().startswith("bearer ") or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Nedostaje token")
    ip = client_ip(request)
    now = time.time()
    if _is_blocked(ip, now):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Previše pogrešnih tokena. Pokušaj ponovno za 15 min.")
    th = hash_token(token)
    user = db.scalar(select(User).where(User.token_hash == th))
    if user is None:
        _fail(ip, th, now, db)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Neispravan token. Upiši ispravan token u Postavkama.")
    if not user.active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Račun je deaktiviran")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Samo administrator")
    return user
