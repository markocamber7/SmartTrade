from app.models import User
from app.services import opportunities as O


def test_rules():
    assert O.is_opportunity("stock", 75, 65, 0.5)
    assert O.is_opportunity("etf", 72, None, None)
    assert O.is_opportunity("stock", 80, None, 0.0)  # no fundamentals source: not required
    assert not O.is_opportunity("stock", 69, 80, 1.0)
    assert not O.is_opportunity("stock", 80, 50, 1.0)
    assert not O.is_opportunity("etf", 80, None, -0.5)
    assert not O.is_opportunity("crypto", 90, None, 1.0)  # crypto uses the trend rule instead
    assert O.score(80, 60, 0.0) == 63.3


def test_run_never_pushes_demo_and_caps(db, monkeypatch):
    db.add(User(name="t", token_hash="x"))
    db.commit()
    items = [
        {
            "symbol": f"S{i}",
            "name": f"S{i}",
            "kind": "trend",
            "score": 90 - i,
            "why": ["x"],
            "is_demo": False,
            "followed": False,
        }
        for i in range(5)
    ] + [
        {"symbol": "DEMO1", "name": "d", "kind": "trend", "score": 99, "why": ["x"], "is_demo": True, "followed": False}
    ]
    monkeypatch.setattr(O, "scan", lambda db: {"items": items, "n_real": 5, "n_demo": 1})
    calls = []

    def fake_notify(db, user, category, title, body, url="/", dedup_key=""):
        calls.append(title)
        return "sent"

    import app.services.notifier as notifier

    monkeypatch.setattr(notifier, "notify", fake_notify)
    res = O.run(db)
    assert not any("DEMO1" in c for c in calls)
    assert res["pushed"] == len(calls) <= O.PUSH_PER_DAY


def test_user_can_turn_off(db, monkeypatch):
    u = User(name="t", token_hash="y", notify_opportunities=False)
    db.add(u)
    db.commit()
    monkeypatch.setattr(
        O,
        "scan",
        lambda db: {
            "items": [
                {"symbol": "A", "name": "A", "kind": "k", "score": 90, "why": [], "is_demo": False, "followed": False}
            ],
            "n_real": 1,
            "n_demo": 0,
        },
    )
    import app.services.notifier as notifier

    monkeypatch.setattr(notifier, "notify", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not push")))
    assert O.run(db)["pushed"] == 0
