from datetime import datetime

import numpy as np
import pandas as pd

from app.services import night_hunt as S
from lab import hunt139 as L
from lab.hunt138 import Hunt, trade_list


def _bars(n: int = 600, seed: int = 3, freq: str = "4h") -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.01, n)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * (1 + rng.uniform(0, 0.004, n))
    lo = np.minimum(o, c) * (1 - rng.uniform(0, 0.004, n))
    idx = pd.date_range("2026-06-01", periods=n, freq=freq, tz="UTC")
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c}, index=idx)


IDEA = {
    "timeframe": "H4",
    "direction": "both",
    "entry": [{"kind": "breakout", "n": 22}],
    "stop_atr": 2.0,
    "target_r": 1.5,
    "max_bars": 8,
}
W = {
    "key": "t-1",
    "round": 140,
    "class": "Zlato",
    "tf": "H4",
    "text": "x",
    "idea": IDEA,
    "grammar": "139",
    "symbols": ["PAXGUSDT"],
    "weekdays_only": True,
    "cost": 0.00025,
    "swap": 0.0002,
    "test": {"n": 1, "mean_r": 0.1, "p": 0.01, "win": 0.5, "pf": 1.2},
}


def test_trade_list_matches_hunt_backtest():
    df = _bars()
    h = Hunt.__new__(Hunt)
    h.cost, h.swap, h.sigfn = 0.00025, 0.0002, L.signals
    a = h.backtest(df, IDEA)
    b = trade_list(df, IDEA, 0.00025, 0.0002, L.signals(df, IDEA))
    assert len(a) > 10 and [x[1] for x in a] == [t["net_r"] for t in b]


def test_track_forward_filter_and_pending():
    df = _bars()
    out = S.track(W, {"PAXGUSDT": df}, forward_start="2000-01-01")
    assert out["n"] + len(out["open"]) > 10
    late = S.track(W, {"PAXGUSDT": df}, forward_start=str((df.index[-1] + pd.Timedelta(days=1)).date()))
    assert late["n"] == 0 and late["pending"] == []
    sig = L.signals(df, IDEA)
    assert bool(out["pending"]) == (sig[-1] != 0)


def test_fetch_drops_forming_candle_and_weekends():
    t0 = int(pd.Timestamp("2026-12-11 08:00", tz="UTC").value // 10**6)  # Friday
    k = [[t0 + i * 14_400_000, "1", "1", "1", str(1 + i)] for i in range(10)]
    df = S.fetch("PAXGUSDT", "H4", True, now=datetime(2026, 12, 12, 20), get=lambda url, params: k)
    assert all(df.index.weekday < 5) and len(df) == 4  # Fri 08, 12, 16, 20 closed; Sat dropped


def test_messages_digest_and_state():
    data = {
        "rules": [
            {"key": "a", "class": "Kripto", "pending": [{"symbol": "BTCUSDT", "dir": 1, "bar": "2026-12-13 00:00"}]},
            {"key": "b", "class": "Kripto", "pending": [{"symbol": "ETHUSDT", "dir": -1, "bar": "2026-12-13 00:00"}]},
        ]
    }
    msgs = S.messages(data)
    assert len(msgs) == 1 and msgs[0][0] == "night:Kripto:2026-12-13 00:00" and "BTC LONG" in msgs[0][2]
    assert S.state(5, 0.2, 0.01).startswith("premalo") and S.state(40, 0.2, 0.01) == "prolaz"
    assert S.state(40, -0.1, 0.9) == "pad"


def test_winners_file_is_valid():
    for w in S.winners():
        assert w["grammar"] in ("138", "139") and w["tf"] in S.INTERVAL and w["symbols"]
        assert w["test"]["mean_r"] > 0


def test_run_passes_rank_and_rounds(monkeypatch):
    df = _bars()
    k = [[int(t.value // 10**6), str(o), str(h), str(lo), str(c)] for t, o, h, lo, c in df.itertuples()]
    w2 = {**W, "key": "t-2", "round": 150, "rank": {"max_dd_r": 3.5, "last12_mean_r": 0.2}}
    monkeypatch.setattr(S, "winners", lambda: [W, w2])
    out = S.run(now=datetime(2026, 12, 20), get=lambda url, params: k)
    assert out["rounds"] == "140–150"
    assert out["rules"][0]["rank"] is None and out["rules"][1]["rank"]["max_dd_r"] == 3.5


def test_forward_pass_needs_bh_across_rules(monkeypatch):
    df = _bars()
    k = [[int(t.value // 10**6), str(o), str(h), str(lo), str(c)] for t, o, h, lo, c in df.itertuples()]
    ws = [{**W, "key": f"t-{i}"} for i in range(20)]
    monkeypatch.setattr(S, "winners", lambda: ws)
    fake = iter([0.04] + [0.9] * 19)

    def track(w, frames):
        p = next(fake)
        return {"closed": [], "open": [], "pending": [], "n": 40, "mean_r": 0.1, "p": p}

    monkeypatch.setattr(S, "track", track)
    out = S.run(now=datetime(2026, 12, 20), get=lambda url, params: k)
    assert out["rules"][0]["state"] == "nejasno (BH)"  # 0.04 alone passes, but not after BH over 20 rules
