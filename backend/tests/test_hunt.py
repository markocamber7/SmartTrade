"""Round 38: strategy hunt — grammar, causal signals, backtest fills, sieve, registry, Claude sees training only."""

from __future__ import annotations

import json
import random

import numpy as np
import pandas as pd
import pytest

from app.services import hunt as HU
from lab import hunt as H


def frame(close: np.ndarray, start: str = "2021-01-01", freq: str = "4h") -> pd.DataFrame:
    idx = pd.date_range(start, periods=len(close), freq=freq, tz="UTC")
    o = np.r_[close[0], close[:-1]]
    return pd.DataFrame(
        {
            "open": o,
            "high": np.maximum(o, close) * 1.002,
            "low": np.minimum(o, close) * 0.998,
            "close": close,
            "volume": np.ones(len(close)) * 10,
            "taker_buy": np.ones(len(close)) * 5,
        },
        index=idx,
    )


def walk(n: int, seed: int = 0, drift: float = 0.0) -> np.ndarray:
    r = np.random.default_rng(seed).normal(drift, 0.01, n)
    return 100 * np.exp(np.cumsum(r))


def test_validate_clamps_and_rejects():
    v = H.validate({"entry": [{"kind": "breakout", "n": 5000}], "stop_atr": 99, "max_bars": 1, "target_r": 0.3})
    assert v["entry"][0]["n"] == 100 and v["stop_atr"] == 4 and v["max_bars"] == 3 and v["target_r"] == 1.0
    with pytest.raises(ValueError):
        H.validate({"entry": [{"kind": "exec", "n": 1}]})
    with pytest.raises(ValueError):
        H.validate({"entry": []})
    e = H.validate({"entry": [{"kind": "ema_trend", "fast": 80, "slow": 30}]})["entry"][0]
    assert e["fast"] < e["slow"]


def test_random_ideas_are_valid_and_seeded():
    a = [H.random_idea(random.Random(3)) for _ in range(2)]
    assert a[0] == a[1]
    assert H.validate(a[0]) == a[0]


@pytest.mark.parametrize("seed", range(6))
def test_signals_are_causal(seed):
    idea = H.random_idea(random.Random(seed))
    df = frame(walk(900, seed))
    full = H.signals(df, idea)
    cut = H.signals(df.iloc[:600], idea)
    assert (full[:600] == cut).all()


@pytest.mark.parametrize("seed", range(12))
def test_ict_signals_are_causal(seed):
    idea = H.random_idea(random.Random(seed), "ict")
    assert idea["timeframe"] == "H1" and set(c["kind"] for c in idea["entry"]) & set(H.ICT_KINDS)
    df = frame(walk(1500, seed), freq="1h")
    full = H.signals(df, idea)
    cut = H.signals(df.iloc[:1000], idea)
    assert (full[:1000] == cut).all()
    H.describe(idea)
    compile(H.freqtrade_strategy(idea, "Y"), "y.py", "exec")


def test_asia_sweep_and_true_open_hours():
    df = frame(walk(48, 1), freq="1h")
    ah, al, to, hour = H._day_ref(df)
    assert np.isnan(al[:6]).all() and np.isfinite(al[6]) and np.isnan(to[:4]).all() and to[5] == df["open"].iloc[4]
    assert al[10] == df["low"].iloc[:6].min()


def test_backtest_stop_first_and_cost():
    close = np.r_[np.full(40, 100.0), 101.0, 100.0, 100.0]
    df = frame(close)
    df.iloc[41, df.columns.get_loc("low")] = 90.0  # the entry bar hits the stop and the target
    df.iloc[41, df.columns.get_loc("high")] = 130.0
    idea = H.validate({"entry": [{"kind": "breakout", "n": 10}], "stop_atr": 1, "target_r": 1, "max_bars": 5})
    tr = H.backtest(df, idea)
    assert tr and tr[0]["why"] == "SL"
    assert tr[0]["net_r"] < -1  # full loss plus 0.18 % cost


def test_sieve_stops_at_training():
    df = frame(walk(400, 1))
    idea = H.validate({"entry": [{"kind": "breakout", "n": 100}, {"kind": "rsi_below", "n": 2, "level": 10}]})
    r = H.evaluate(idea, {"BTCUSDT": df}, budget=5)
    assert r["stage"] == "trening" and r["verdict"] == "pao na treningu" and "test" not in r


def test_feedback_has_training_only():
    rows = [
        {"idea": {"a": 1}, "result": {"train": {"n": 40, "mean_r": 0.1}, "valid": {"n": 20, "mean_r": 0.3}}},
    ]
    fb = H.train_feedback(rows)
    assert fb == [{"idea": {"a": 1}, "train_n": 40, "train_mean_r": 0.1}]


def test_freqtrade_export_is_dry_run_strategy():
    idea = H.validate({"entry": [{"kind": "ema_trend", "fast": 20, "slow": 50}, {"kind": "rsi_below", "n": 14}]})
    code = H.freqtrade_strategy(idea, "X1")
    assert "class X1(IStrategy)" in code and "dry_run" in code and "NEPOTVRĐENO" in code
    compile(code, "x.py", "exec")


def dataset() -> dict:
    d = frame(walk(2200, 2, 0.0003), freq="1D")
    h = frame(walk(13000, 3, 0.00005))
    return {"H4": {"BTCUSDT": h}, "D": {"BTCUSDT": d}}


class FakeClient:
    def __init__(self, ideas):
        self.ideas = ideas
        self.prompts: list[str] = []
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.prompts.append(kw["messages"][0]["content"])
        assert kw["output_config"]["format"]["type"] == "json_schema"

        class B:
            type = "text"
            text = json.dumps({"ideas": self.ideas})

        class R:
            stop_reason = "end_turn"
            content = [B()]

        return R()


def test_round_registry_budget_and_claude(monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    ds = dataset()
    first = HU.run_round(None, k=3, dataset=ds)
    assert first["proposer"] == "nasumični generator" and first["budget"] == 3
    claude_idea = {
        "name": "proboj",
        "why": "trend",
        "timeframe": "D",
        "direction": "long",
        "entry": [{"kind": "breakout", "n": 20}],
        "stop_atr": 2,
        "target_r": 0,
        "max_bars": 20,
    }
    fc = FakeClient([claude_idea, {"entry": [{"kind": "rm -rf"}]}])
    second = HU.run_round(None, k=2, dataset=ds, client=fc)
    assert second["proposer"] == "Claude" and second["budget"] == 5
    assert '"valid"' not in fc.prompts[0] and "train_mean_r" in fc.prompts[0]
    v = HU.view()
    assert v["ideas_total"] == 5 and v["rounds"] == 2
    assert v["alpha_next"] == pytest.approx(0.05 / 6)
    alphas = [r["alpha"] for r in v["recent"] if r["alpha"] is not None]
    assert all(a <= 0.05 for a in alphas)
    assert v["recent"][1]["why"] == "trend"  # the invalid second idea was replaced by a random one
    assert "class SmartTradeHunt4" in (HU.export(4) or "")
    assert HU.export(99) is None


def test_api_view_and_admin_run(client, monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTTRADE_CACHE_DIR", str(tmp_path))
    r = client.get("/api/hunt")
    assert r.status_code == 200 and r.json()["status"] == "čeka"
    monkeypatch.setattr(HU, "data", lambda refresh=True, family="base": dataset())
    r = client.post("/api/hunt/run")
    assert r.status_code == 200 and r.json()["ideas"] == 6
    assert client.get("/api/hunt/export/1").text.startswith('"""Generated by SmartTrade')


def test_round43_neighbours_skip_categories_and_clamp():
    idea = H.validate(
        {"timeframe": "H1", "entry": [{"kind": "hour", "h": 8}, {"kind": "breakout", "n": 100}], "stop_atr": 2}
    )
    nbs = H.neighbours(idea)
    assert all(nb["entry"][0]["h"] == 8 for nb in nbs)  # the hour is a category, never moved
    assert {nb["entry"][1]["n"] for nb in nbs} >= {80}  # 100 * 1.2 is clamped back to 100, so only 80 is new
    assert all(H.validate(nb) == nb for nb in nbs)


def test_round43_luck_rejects_random_signals():
    df = frame(walk(13000, 5))
    idea = H.validate({"entry": [{"kind": "momentum", "n": 3, "pct": 0}], "direction": "both", "max_bars": 5})
    parts = H.split_r({"BTCUSDT": H.backtest(df, idea)})
    lk = H.luck(idea, {"BTCUSDT": df}, float(np.mean(parts["valid"])))
    assert 0 < lk["p"] <= 1 and lk["draws"] == H.LUCK_DRAWS
    impossible = H.luck(idea, {"BTCUSDT": df}, 99.0)
    assert impossible["passes"] and impossible["p"] < 0.01
    assert not H.luck(idea, {"BTCUSDT": df}, -99.0)["passes"]
