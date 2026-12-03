"""Baza znanja: concept extraction, idea mapping, protocol gates, API, and causality of the round-23 families."""

from __future__ import annotations

import numpy as np
import pytest

from app.services import knowledge as K

TRANSCRIPT = (
    "Today in the New York killzone we wait for a liquidity sweep of the previous day low, then displacement with a "
    "market structure shift that leaves a fair value gap. Enter in the FVG, stop below the sweep. Daily bias first."
)


def test_find_concepts_ict_and_classic():
    c = K.find_concepts(TRANSCRIPT)
    for k in ("sweep", "mss", "fvg", "displacement", "pdhl", "daily_bias", "new_york", "killzone"):
        assert k in c
    c2 = K.find_concepts("RSI oversold under 30 and a MACD cross above the 200 EMA, Bollinger squeeze breakout")
    for k in ("rsi", "macd", "ma", "bollinger", "squeeze", "breakout"):
        assert k in c2


def test_ideas_map_to_registered_families_with_valid_params():
    from engine.strategies.registry import FAMILIES, StrategyConfig

    keys = [c["key"] for c in K.CONCEPTS]
    ideas = K.ideas_from_concepts(keys)
    fams = {i["family"] for i in ideas}
    assert {"ict2022", "judas", "crt_cisd", "rsi_rev", "macd_cross", "silver_bullet", "orb2"} <= fams
    for i in ideas:
        assert i["family"] in FAMILIES
        assert i["grid"], i["title"]
        for p in i["grid"]:
            StrategyConfig(i["family"], p).entry_tf  # noqa: B018  (params must resolve a timeframe)


def test_ict_idea_uses_text_details():
    ideas = K.ideas_from_concepts(K.find_concepts(TRANSCRIPT))
    ict = next(i for i in ideas if i["family"] == "ict2022")
    assert {p["session"] for p in ict["grid"]} == {"ny_am"}
    assert {p["liq"] for p in ict["grid"]} == {"pdhl"}
    assert any(p.get("f_dbias") for p in ict["grid"])  # daily-bias combination added


def test_unknown_concepts_are_reported_not_invented():
    c = K.find_concepts("Order block plus breaker and an unicorn setup")
    assert "order_block" in c and "breaker" in c
    assert K.ideas_from_concepts(c) == []
    assert "Order block" in K.missing_blocks(c)


def test_parse_srt():
    srt = "1\n00:00:01,000 --> 00:00:02,000\nliquidity sweep\n\n2\n00:00:03,000 --> 00:00:04,000\n<i>then FVG</i>\n"
    assert K.parse_upload("a.srt", srt) == "liquidity sweep then FVG"


def test_youtube_id():
    assert K.youtube_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=1") == "dQw4w9WgXcQ"
    assert K.youtube_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert K.youtube_id("https://x.com/a/status/1") is None


def test_add_doc_creates_ideas_once(db):
    K.ensure_seed(db)
    n0 = len(K.overview(db)["ideas"])
    assert n0 > 0  # built-in summaries already produce ideas
    r = K.add_doc(db, title="RSI video", text="RSI oversold bounce with the 200 SMA trend filter", kind="transcript")
    assert any("RSI" in t for t in r["new_ideas"])
    r2 = K.add_doc(db, title="isti", text="RSI oversold bounce with the 200 SMA trend filter", kind="transcript")
    assert r2["new_ideas"] == []  # identical idea is not queued twice
    assert "RSI" in r["writeup"]


class _FakeCtx:
    pass


def test_process_queue_gates(db, monkeypatch):
    """Variants are judged with the fixed protocol; a variant that misses n>=30 in any cell is rejected."""
    K.ensure_seed(db)
    K.add_doc(db, title="macd", text="MACD cross strategy", kind="transcript")
    calls = []

    def fake(ctxs, family, params):
        calls.append(family)
        good = family == "macd_cross" and params == {"tf": "H1", "zero": False, "exit": "rr2", "be": False}
        n = 40 if good else 10
        cells = {
            f"{s}/{p}": {"n": n, "mean_r": 0.3 if good else -0.1, "win": 0.5} for s in "EG" for p in ("train", "val")
        }
        return {
            "params": params,
            "config_id": f"{family}-{len(calls)}",
            "cells": cells,
            "n": 4 * n,
            "mean_r": 0.3 if good else -0.1,
            "win": 0.5,
            "p": 1e-6 if good else 0.9,
            "cells_ok": good,
        }

    monkeypatch.setattr(K, "test_variant", fake)
    K.process_queue(db, max_ideas=50, ctxs={"EURUSD": _FakeCtx()})
    ov = K.overview(db)
    macd = next(i for i in ov["ideas"] if i["family"] == "macd_cross")
    assert macd["status"] == "passed" and len(macd["passed_variants"]) == 1
    others = [i for i in ov["ideas"] if i["family"] != "macd_cross"]
    assert others and all(i["status"] == "rejected" for i in others)


def test_api_flow_and_automation_guard(client):
    ov = client.get("/api/knowledge").json()
    assert len(ov["sources"]) == 6 and "ICT (Inner Circle Trader)" in [s["name"] for s in ov["sources"]]
    assert all(s["url"].startswith("https://") for s in ov["sources"])
    r = client.post("/api/knowledge/docs", json={"title": "x", "text": "kratko"})
    assert r.status_code == 400
    r = client.post(
        "/api/knowledge/docs", json={"title": "BB", "text": "Bollinger band fade on the H1 chart", "kind": "post"}
    )
    assert r.status_code == 200 and r.json()["new_ideas"]
    ideas = client.get("/api/knowledge").json()["ideas"]
    ts = next(i for i in ideas if i["family"] == "bollinger")
    r = client.post(f"/api/knowledge/ideas/{ts['id']}/automate", json={"config_id": "nope"})
    assert r.status_code == 400  # never automate a variant that did not pass
    r = client.post("/api/knowledge/image", files={"file": ("a.png", b"\x89PNG", "image/png")})
    assert r.status_code == 400  # no Claude key in tests -> explained, not faked
    d = client.get("/api/knowledge/dictionary").json()["concepts"]
    assert any(c["key"] == "fvg" and c["status"] in ("usuglašeno", "jedan izvor") for c in d)


def _truncate(ctx, t_close: int):
    from engine.strategies.context import Context

    bars = {}
    for tf, b in ctx.bars.items():
        n = int(np.searchsorted(b.ct, t_close, side="right"))
        bars[tf] = b.slice(0, n)
    return Context(bars, ctx.cost)


@pytest.mark.slow
@pytest.mark.parametrize(
    "family,params",
    [
        ("ict2022", dict(tf="M5", session="london", liq="pdhl", entry="fvg", htf="H4", exit="rr2", be=False)),
        (
            "ict2022",
            dict(tf="M15", session="all", liq="H4", entry="ote", htf="none", target="origin", exit="htf_liq", be=False),
        ),
        ("judas", dict(tf="M15", window="both", bias="pd", target="pdhl", exit="range", be=False)),
        ("crt_cisd", dict(tf="M15", htf_c="H4", session="all", exit="crt", be=False)),
        ("rsi_rev", dict(tf="H1", lo=30, hi=70, trend="sma200", exit="rr2", be=False)),
    ],
)
def test_round23_families_are_causal(family, params):
    from engine.strategies.registry import StrategyConfig, generate_signals
    from lab.run import build_contexts

    cfg = StrategyConfig(family, params)
    e = build_contexts("real", [2023])["EURUSD"]
    full = generate_signals(e, cfg)
    assert len(full) >= 3
    b = e.bars[cfg.entry_tf]
    for s in full[-3:]:
        cut = int(b.ct[s.i])
        got = [x for x in generate_signals(_truncate(e, cut), cfg) if x.i == s.i]
        assert len(got) == 1, f"{family}: signal at {s.i} not reproducible from past data"
        assert got[0].entry == pytest.approx(s.entry) and got[0].stop == pytest.approx(s.stop)
        if s.target is not None:
            assert got[0].target == pytest.approx(s.target)
