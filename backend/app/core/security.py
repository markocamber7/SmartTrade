"""Authentication: the API_TOKEN / admin-issued tokens, and email + password accounts with login sessions."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.models import AuthSession, User


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ------------------------------------------------------------------ passwords (stdlib scrypt, per-user salt)
_N, _R, _P = 2**14, 8, 1
SESSION_IDLE_DAYS = 30  # a login session unused this long expires


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(dk) // 2
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got.hex(), dk)


def new_session(db: Session, user: User) -> str:
    """Start a login session and return its token (shown once; only the hash is stored)."""
    token = "ss_" + secrets.token_urlsafe(32)
    db.add(AuthSession(user_id=user.id, token_hash=hash_token(token)))
    db.commit()
    return token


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


def _session_user(db: Session, th: str) -> User | None:
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == th))
    if sess is None:
        return None
    now = datetime.now(UTC)
    last = sess.last_used if sess.last_used.tzinfo else sess.last_used.replace(tzinfo=UTC)
    if now - last > timedelta(days=SESSION_IDLE_DAYS):
        db.delete(sess)
        db.commit()
        return None
    if now - last > timedelta(minutes=5):  # don't write on every request
        sess.last_used = now
        db.commit()
    return db.get(User, sess.user_id)


def login_guard(request: Request) -> tuple[str, float]:
    """Same per-IP block as wrong tokens: raise 429 while blocked."""
    ip, now = client_ip(request), time.time()
    if _is_blocked(ip, now):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Previše pogrešnih pokušaja. Pokušaj ponovno za 15 min.")
    return ip, now


def login_failed(db: Session, ip: str, now: float, attempt: str) -> None:
    _fail(ip, hash_token(attempt), now, db)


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
        user = _session_user(db, th)
    if user is None:
        _fail(ip, th, now, db)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Prijava je istekla ili token ne vrijedi. Prijavi se ponovno."
        )
    if not user.active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Račun je deaktiviran")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Samo administrator")
    return user
