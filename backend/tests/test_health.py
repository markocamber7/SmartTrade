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
