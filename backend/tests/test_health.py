def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["db"] is True
    assert body["status"] == "ok"


def test_auth_required(client):
    r = client.get("/api/me", headers={"Authorization": ""})
    assert r.status_code == 401
    r = client.get("/api/me", headers={"Authorization": "Bearer wrong"})
    assert r.status_code == 401


def test_me(client):
    r = client.get("/api/me")
    assert r.status_code == 200
    assert "nije financijski savjet" in r.json()["disclaimer"]


def test_security_headers_and_prod_guard(client, monkeypatch):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    import pytest

    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setattr(get_settings(), "app_env", "prod")
    monkeypatch.setattr(get_settings(), "api_token", "change-me-local-token")
    with pytest.raises(RuntimeError):
        create_app()
