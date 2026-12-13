"""Round 39: seven-agent council — vetoes cannot be overruled, Claude only decides without a veto, push, measurement."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from app.models import ExecutedTrade, NewsItem, NotificationLog, TradeSignal, User
from app.services import council as CO

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)


def _user(db, **rules) -> User:
    u = User(name="C", token_hash=f"c{id(rules)}", prop_rules=rules or None, active=True)
    db.add(u)
    db.commit()
    return u


def _sig(db, key="k1", rr=2.0, validated=True, symbol="EURUSD", demo=False, result=None, created=NOW) -> TradeSignal:
    s = TradeSignal(
        key=key,
        strategy="t",
        symbol=symbol,
        direction="long",
        phase="order_ready",
        entry=1.1,
        stop=1.09,
        target=1.12,
        rr=rr,
        validated=validated,
        is_demo=demo,
        result_r=result,
        meta={},
        created_at=created,
    )
    db.add(s)
    db.commit()
    return s


def _cpi(db, at=NOW + timedelta(minutes=10)):
    db.add(
        NewsItem(
            title="USD: CPI m/m",
            url="https://www.forexfactory.com/calendar",
            source="Forex Factory",
            published_at=at,
            kind="CALENDAR",
            impact="high",
            symbols=["MACRO", "USD"],
            dedup_key=f"cpi-{at.isoformat()}",
        )
    )
    db.commit()


def _no_deep(monkeypatch, macro_dir=None):
    d = None if macro_dir is None else {"pillars": {"macro": {"dir": macro_dir, "score": 0.5 * macro_dir}}}
    monkeypatch.setattr(CO, "_deep", lambda db, s: d)


class FakeClient:
    def __init__(self, decision="PRESKOČI"):
        self.calls = 0
        self.decision = decision
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        assert kw["output_config"]["format"]["type"] == "json_schema"
        dec = self.decision

        class B:
            type = "text"
            text = json.dumps({"decision": dec, "confidence": 2, "reason": "Makro nejasan."})

        class R:
            stop_reason = "end_turn"
            content = [B()]

        return R()


def test_lumen_veto_cannot_be_overruled_by_claude(db, monkeypatch):
    _no_deep(monkeypatch, macro_dir=1)
    _cpi(db)
    s = _sig(db)
    fc = FakeClient("UZMI")
    rec = CO.convene(db, s, NOW, client=fc)
    assert rec["decision"] == "PRESKOČI" and rec["hermes"]["by"] == "veto" and "Lumen" in rec["hermes"]["text"]
    assert fc.calls == 0


def test_rule_call_without_claude(db, monkeypatch):
    _no_deep(monkeypatch, macro_dir=1)
    s = _sig(db)  # RR ok + validated; no desk analysis → grade B, macro for → UZMI
    rec = CO.convene(db, s, NOW)
    assert rec["reports"]["hydra"]["grade"] == "B"
    assert rec["decision"] == "UZMI" and rec["hermes"]["by"] == "pravilo"
    s2 = _sig(db, key="k2", rr=1.0, validated=False)
    assert CO.convene(db, s2, NOW)["decision"] == "PRESKOČI"  # grade C is a veto


def test_claude_decides_when_no_veto(db, monkeypatch):
    _no_deep(monkeypatch, macro_dir=-1)
    fc = FakeClient("PRESKOČI")
    rec = CO.convene(db, _sig(db), NOW, client=fc)
    assert fc.calls == 1 and rec["hermes"]["by"] == "Claude" and rec["decision"] == "PRESKOČI"


def test_sentinel_is_per_user_and_always_on(db, monkeypatch):
    _no_deep(monkeypatch, macro_dir=1)
    u = _user(db, enabled=False, max_losses_row=2)
    for i in range(2):
        db.add(
            ExecutedTrade(
                user_id=u.id,
                symbol="EURUSD",
                direction="long",
                opened_at=NOW - timedelta(hours=3 - i),
                entry=1.1,
                stop=1.09,
                risk_pct=0.5,
                closed_at=NOW - timedelta(hours=2 - i),
                r=-1.0,
            )
        )
    db.commit()
    s = _sig(db)
    v = CO.for_user(db, s, u, NOW)
    assert v["shared_decision"] == "UZMI" and v["decision"] == "PRESKOČI" and v["sentinel"]["veto"]


def test_run_pushes_once_and_skips_demo(db, monkeypatch):
    _no_deep(monkeypatch, macro_dir=1)
    u = _user(db)
    monkeypatch.setattr(CO, "notify", lambda db, user, cat, title, body, url, dedup_key: _log(db, user, dedup_key))
    _sig(db, created=NOW - timedelta(minutes=5))
    _sig(db, key="demo", demo=True, created=NOW - timedelta(minutes=5))
    r1 = CO.run(db, NOW)
    r2 = CO.run(db, NOW)
    assert r1["signals"] == 1 and r1["convened"] == 1 and r1["sent"] == 1
    assert r2["convened"] == 0 and r2["sent"] == 0
    assert db.query(NotificationLog).filter_by(user_id=u.id).count() == 1


def _log(db, user, key):
    db.add(NotificationLog(user_id=user.id, dedup_key=key, category="COUNCIL", title="t", body="b", status="sent"))
    db.commit()
    return "sent"


def test_measure_needs_samples(db):
    for i in range(3):
        s = _sig(db, key=f"m{i}", result=1.0)
        s.meta = {"council": {"decision": "UZMI"}}
    db.commit()
    m = CO.measure(db)
    assert m["take"]["n"] == 3 and not m["passed"] and m["state"].startswith("premalo")


def test_api_view(client):
    r = client.get("/api/council")
    assert r.status_code == 200
    j = r.json()
    assert j["round"] == 39 and j["items"] == [] and "nalog se nikad ne šalje" in j["note"]
