from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(db_engine):
    from app.api import auth
    from app.core import security
    from app.main import create_app

    security._fails.clear()
    security._blocked.clear()
    auth._signups.clear()
    with TestClient(create_app()) as c:
        yield c


def _reg(c, email="ana@example.com", pw="tajna-lozinka-1", name="Ana"):
    return c.post("/api/auth/register", json={"name": name, "email": email, "password": pw})


def test_register_login_logout_flow(client):
    assert client.get("/api/auth/config").json()["signup"] is True
    r = _reg(client)
    assert r.status_code == 200, r.text
    tok = r.json()["token"]
    assert r.json()["user"] == {
        "id": r.json()["user"]["id"],
        "name": "Ana",
        "email": "ana@example.com",
        "plan": "free",
        "is_admin": False,
    }
    h = {"Authorization": f"Bearer {tok}"}
    me = client.get("/api/me", headers=h).json()
    assert me["email"] == "ana@example.com" and me["plan"] == "free" and me["is_admin"] is False
    # admin-only stays closed for a self-registered account
    assert client.get("/api/admin/users", headers=h).status_code == 403
    # login (email is case-insensitive) gives a second, independent session
    r2 = client.post("/api/auth/login", json={"email": " ANA@example.com ", "password": "tajna-lozinka-1"})
    assert r2.status_code == 200 and r2.json()["token"] != tok
    assert client.post("/api/auth/logout", headers=h).json() == {"ok": True}
    assert client.get("/api/me", headers=h).status_code == 401
    assert client.get("/api/me", headers={"Authorization": f"Bearer {r2.json()['token']}"}).status_code == 200


def test_register_rejects_bad_input_and_duplicates(client):
    assert _reg(client, email="nije-mail").status_code == 422
    assert _reg(client, pw="kratka").status_code == 422
    assert _reg(client, pw="12345678").status_code == 422
    assert _reg(client).status_code == 200
    dup = _reg(client, email="Ana@Example.com")
    assert dup.status_code == 409 and "već postoji" in dup.json()["detail"]


def test_password_is_hashed_and_wrong_password_fails(client, db):
    from app.models import User

    _reg(client)
    u = db.query(User).filter(User.email == "ana@example.com").one()
    assert u.password_hash.startswith("scrypt$") and "tajna" not in u.password_hash
    bad = client.post("/api/auth/login", json={"email": "ana@example.com", "password": "kriva-lozinka"})
    assert bad.status_code == 401 and bad.json()["detail"] == "Pogrešan e-mail ili lozinka."
    # unknown email answers exactly the same (no account probing)
    unk = client.post("/api/auth/login", json={"email": "nitko@example.com", "password": "kriva-lozinka"})
    assert unk.status_code == 401 and unk.json()["detail"] == bad.json()["detail"]


def test_login_brute_force_blocks_ip(client):
    from app.core import security

    _reg(client)
    for i in range(security.FAIL_LIMIT):
        client.post("/api/auth/login", json={"email": "ana@example.com", "password": f"pogodak-{i}"})
    r = client.post("/api/auth/login", json={"email": "ana@example.com", "password": "tajna-lozinka-1"})
    assert r.status_code == 429


def test_signup_can_be_disabled(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "allow_signup", False)
    assert client.get("/api/auth/config").json()["signup"] is False
    assert _reg(client).status_code == 403


def test_signups_per_ip_are_limited(client):
    from app.api import auth

    codes = [_reg(client, email=f"u{i}@example.com").status_code for i in range(auth.SIGNUPS_PER_IP_HOUR + 1)]
    assert codes[:-1] == [200] * auth.SIGNUPS_PER_IP_HOUR and codes[-1] == 429


def test_owner_sets_email_password_then_logs_in(client):
    owner = {"Authorization": "Bearer test-token"}
    r = client.post(
        "/api/auth/credentials", headers=owner, json={"email": "vlasnik@example.com", "password": "nova-lozinka-9"}
    )
    assert r.status_code == 200 and r.json()["user"]["is_admin"] is True
    lg = client.post("/api/auth/login", json={"email": "vlasnik@example.com", "password": "nova-lozinka-9"})
    assert lg.status_code == 200 and lg.json()["user"]["is_admin"] is True
    # changing it again needs the current password
    again = client.post(
        "/api/auth/credentials", headers=owner, json={"email": "vlasnik@example.com", "password": "druga-lozinka-9"}
    )
    assert again.status_code == 403
    ok = client.post(
        "/api/auth/credentials",
        headers=owner,
        json={"email": "vlasnik@example.com", "password": "druga-lozinka-9", "current_password": "nova-lozinka-9"},
    )
    assert ok.status_code == 200


def test_idle_session_expires(client, db):
    from app.core import security
    from app.models import AuthSession

    tok = _reg(client).json()["token"]
    s = db.query(AuthSession).one()
    s.last_used = datetime.now(UTC) - timedelta(days=security.SESSION_IDLE_DAYS + 1)
    db.commit()
    assert client.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    assert db.query(AuthSession).count() == 0
