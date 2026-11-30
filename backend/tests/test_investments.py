from types import SimpleNamespace

from app.core.config import get_settings
from app.services import ai
from app.services.scanner import fundamental_score, technical_score, verdict


class FakeClient:
    def __init__(self, text="Činjenice: x.\nProcjena: y.", stop="end_turn"):
        self.calls = []
        self.text, self.stop = text, stop
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop, model=kw["model"],
                               content=[SimpleNamespace(type="text", text=self.text)],
                               usage=SimpleNamespace(input_tokens=100, output_tokens=50))


def test_ai_fallback_without_key(db):
    r = ai.summarize(db, "scan", {"facts": {"a": 1, "b": None}})
    assert r["source"] == "fallback" and "nema podataka" in r["text"]


def test_ai_uses_cache_and_only_structured_input(db):
    fc = FakeClient()
    p = {"facts": {"tehnicki": 70}}
    r1 = ai.summarize(db, "scan", p, client=fc)
    r2 = ai.summarize(db, "scan", p, client=fc)
    assert r1["source"] == "claude" and r2["source"] == "cache" and len(fc.calls) == 1
    call = fc.calls[0]
    assert call["fallbacks"] == "default" and "nema podataka" in call["system"][0]["text"]
    assert '"tehnicki": 70' in call["messages"][0]["content"]


def test_ai_budget_and_refusal(db, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "ai_daily_token_budget", 120)
    fc = FakeClient()
    ai.summarize(db, "scan", {"facts": {"x": 1}}, client=fc)  # uses 150 tokens
    r = ai.summarize(db, "scan", {"facts": {"x": 2}}, client=fc)
    assert r["source"] == "fallback" and len(fc.calls) == 1
    monkeypatch.setattr(s, "ai_daily_token_budget", 10**9)
    r = ai.summarize(db, "scan", {"facts": {"x": 3}}, client=FakeClient(stop="refusal"))
    assert r["source"] == "fallback"


def test_scores_and_verdict():
    good = {"pe": 15, "revenue_growth": 0.2, "net_margin": 0.25, "roe": 0.3, "debt_to_equity": 0.3}
    f, why = fundamental_score(good)
    assert f is not None and f > 60 and why
    assert fundamental_score({"pe": None})[0] is None
    up = list(100 * 1.002 ** __import__("numpy").arange(300))
    t, _, facts = technical_score(up)
    assert t is not None and t >= 60 and facts["sma200_trend"] == "gore"
    assert technical_score(up[:50])[0] is None
    assert verdict(70, 70)[0] == "BUY" and verdict(30, 30)[0] == "SELL" and verdict(70, 30) == ("HOLD", "ne slažu se")
    assert verdict(None, 80) == ("BUY", "samo tehnika")


def test_investments_api_demo(client):
    d = client.get("/api/investments").json()
    assert d["items"] and d["any_demo"] is True
    it = d["items"][0]
    assert it["verdict"] in {"BUY", "HOLD", "SELL"}
    assert {"fundamental", "technical", "agreement", "summary", "sources"} <= set(it)
