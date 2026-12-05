"""Agentski stol (krug 28): arguments, judge, risk veto, paper outcomes, pre-registered report."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd

from app.services import agents as AG
from app.services.providers.base import CandleDTO

NOW = datetime(2026, 12, 4, 12, tzinfo=UTC)


def fake_deep(
    dirs_short=(1, 1, 1, 0, 1), dirs_long=(1, 0, 1, 1, 0, 0), demo=False, calendar=None, opt_dir=None, p_up=0.5
):
    sn = ["Dnevni bias (D)", "H4 bias", "Order flow (5D profil)", "Vijesti (ton)", "Moment 20D"]
    ln = [
        "Makro (FRED)",
        "COT (veliki igrači)",
        "Cijena vs SMA 200D",
        "Tjedni bias (W)",
        "Moment 250D",
        "Order flow (60D profil)",
    ]
    return {
        "symbol": "EURUSD",
        "name": "EUR/USD",
        "asset_class": "fx",
        "price": 1.10,
        "is_demo": demo,
        "agreement": {"all": False, "dir": 0, "n": 1, "text": "Usklađenost 1/3"},
        "pillars": {"macro": {"calendar": calendar or []}, "options": {"dir": opt_dir, "why": ["max pain"]}},
        "synthesis": {
            "short": {"factors": [{"name": n, "dir": d, "text": ""} for n, d in zip(sn, dirs_short, strict=True)]},
            "long": {"factors": [{"name": n, "dir": d, "text": ""} for n, d in zip(ln, dirs_long, strict=True)]},
        },
        "stats": {
            "sigma_d_pct": 0.5,
            "updown": {"p_up_first": p_up, "up": {"name": "PDH"}, "down": {"name": "PDL"}},
        },
        "levels": [
            {"name": "PDH", "price": 1.12},
            {"name": "PDL", "price": 1.09},
        ],
    }


def test_argue_weights_and_judge():
    bull, bear = AG.argue(fake_deep())
    w = {a["name"]: a["w"] for a in bull}
    assert w["Order flow (5D profil)"] == 2 and w["Makro (FRED)"] == 2 and w["H4 bias"] == 1
    assert not bear
    direction, b, m, plan = AG.judge(fake_deep(), bull, bear)
    assert direction == 1 and b == 9 and m == 0 and plan is not None
    weak = fake_deep(dirs_short=(1, -1, 0, 0, 0), dirs_long=(1, 0, 0, -1, 0, 0))
    assert AG.judge(weak, *AG.argue(weak))[0] == 0


def test_options_and_probability_arguments():
    bull, bear = AG.argue(fake_deep(dirs_short=(0,) * 5, dirs_long=(0,) * 6, opt_dir=-1, p_up=0.2))
    assert {a["name"] for a in bear} == {"Opcije (Deribit)", "Vjerojatnost: prvo dolje"} and not bull


def test_debate_verdict_and_vetoes():
    r = AG.debate(fake_deep(), now=NOW)
    assert r["judge"]["verdict"] == "KUPI" and not r["risk"]["veto"] and r["judge"]["rr"] >= 1
    assert AG.debate(fake_deep(demo=True), now=NOW)["judge"]["verdict"] == "BEZ"
    soon = [{"time": (NOW + timedelta(hours=3)).isoformat(), "title": "USD CPI", "ccy": ["USD"]}]
    v = AG.debate(fake_deep(calendar=soon), now=NOW)
    assert v["judge"]["verdict"] == "BEZ" and "USD CPI" in v["risk"]["veto"][0] and v["judge"]["direction"] == 1
    later = [{"time": (NOW + timedelta(hours=40)).isoformat(), "title": "USD CPI", "ccy": ["USD"]}]
    assert AG.debate(fake_deep(calendar=later), now=NOW)["judge"]["verdict"] == "KUPI"
    assert "nije financijski savjet" in r["note"]


def _bars(path):
    return [CandleDTO(NOW + timedelta(hours=i + 1), 0, h, lo, c, 0) for i, (h, lo, c) in enumerate(path)]


def test_walk_outcomes():
    up = _bars([(1.105, 1.099, 1.104), (1.121, 1.10, 1.12)])
    assert AG.walk(up, NOW, 1.10, 1, 1.12, 1.09, NOW + timedelta(days=1)) == ("cilj", 2.0)
    both = _bars([(1.121, 1.089, 1.10)])
    assert AG.walk(both, NOW, 1.10, 1, 1.12, 1.09, NOW + timedelta(days=1)) == ("poništenje", -1.0)
    flat = _bars([(1.101, 1.099, 1.105)])
    assert AG.walk(flat, NOW, 1.10, 1, 1.12, 1.09, NOW + timedelta(days=1)) is None  # still open
    out = AG.walk(flat, NOW, 1.10, 1, 1.12, 1.09, NOW + timedelta(days=8))
    assert out[0] == "istek" and abs(out[1] - 0.5) < 1e-9
    short = _bars([(1.10, 1.085, 1.086)])
    assert AG.walk(short, NOW, 1.10, -1, 1.09, 1.11, NOW + timedelta(days=1))[0] == "cilj"


def test_record_dedupe_evaluate_and_report(db, monkeypatch):
    from app.models import User
    from app.services.market import SeriesResult

    u = User(name="Marko", token_hash="x" * 64)
    db.add(u)
    db.commit()
    res = AG.debate(fake_deep(), now=NOW)
    v1 = AG.record(db, res, "worker", None, NOW)
    v2 = AG.record(db, res, "worker", None, NOW + timedelta(hours=2))
    assert v1.id == v2.id and v1.status == "open" and v1.verdict == "KUPI"
    bars = _bars([(1.121, 1.10, 1.12)])
    monkeypatch.setattr(AG, "get_series", lambda db, s, tf, n: SeriesResult(s, bars, "test", False, "ok"))
    assert AG.evaluate(db, NOW + timedelta(days=1)) == 1
    db.refresh(v1)
    assert v1.outcome == "cilj" and abs(v1.r - (v1.rr - AG.COST_R)) < 1e-9 and v1.control_r is not None
    rep = AG.report(db, u)
    assert rep["state"] == "premalo" and rep["primary"]["n"] == 1 and rep["validated"] is False


def test_summary_flags_too_good_results():
    class V:
        def __init__(self, r):
            self.r, self.control_r = r, 0.0

    s = AG.summarize([V(1.0) for _ in range(40)] + [V(-1.0) for _ in range(5)])
    assert s["suspicious"] is True and s["win_rate"] > 0.7


def test_agents_endpoints(client, monkeypatch):
    from app.services import quant as QS

    rng = np.random.default_rng(2)
    idx = pd.bdate_range("2023-01-02", periods=700)
    lp = pd.Series(np.log(1.08) + np.cumsum(rng.normal(0, 0.005, len(idx))), index=idx)
    monkeypatch.setattr(
        QS, "daily_log_prices", lambda db, s: {"series": lp, "source": "test", "asset_class": "fx", "demo": False}
    )
    r = client.get("/api/agents/EURUSD")
    assert r.status_code == 200, r.text
    d = r.json()
    assert {"bull", "bear", "risk", "judge"} <= d.keys() and d["judge"]["verdict"] in ("KUPI", "PRODAJ", "BEZ")
    assert d["is_demo"] is True and d["judge"]["verdict"] == "BEZ"  # test data mode is DEMO → always vetoed
    assert client.get("/api/agents/EURUSD").json()["recorded_id"] == d["recorded_id"]
    rep = client.get("/api/agents").json()
    assert rep["state"] == "premalo" and rep["mine"] and rep["mine"][0]["symbol"] == "EURUSD"
    assert client.get("/api/agents/NEPOSTOJI").status_code == 404
