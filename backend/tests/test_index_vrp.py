import numpy as np
import pandas as pd

from app.services import index_vrp as S
from lab import vrp127 as L


def _series(n: int = 400, seed: int = 5) -> tuple[pd.Series, pd.Series]:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2025-01-02", periods=n)
    px = pd.Series(5000 * np.exp(np.cumsum(rng.normal(0, 0.01, n))), index=idx)
    iv = pd.Series(rng.uniform(12, 30, n), index=idx)
    return px, iv


def test_matches_lab_rule():
    px, iv = _series()
    lab = pd.DataFrame(L.trades(px, iv, "X"))
    app = pd.DataFrame(S.track(px, iv, forward_start="2000-01-01")["closed"])
    assert len(app) == len(lab) > 10
    assert np.allclose(app.net_pct.to_numpy(), lab.net.to_numpy())


def test_open_cycle_and_breakeven():
    px, iv = _series()
    out = S.track(px, iv, forward_start=str(px.index[-5].date()))
    assert out["closed"] == [] and out["open"]["start"] == str(px.index[-5].date())
    op = out["open"]
    assert op["breakeven_low"] < op["s0"] < op["breakeven_high"]
    assert S.track(px, iv, forward_start="2100-01-01")["open"] is None


def test_run_messages_summary():
    px, iv = _series(n=700)  # reaches past FORWARD_START
    data = S.run(get=lambda sid: iv if sid.endswith("CLS") else px)
    assert all(m["status"] == "ok" for m in data["markets"])
    keys = [k for k, _, _ in S.messages(data)]
    assert any(k.startswith("ivrp:in:US500:") for k in keys)
    s = S.summary([{"closed": [{"net_pct": 1.0}, {"net_pct": -0.5}]}])
    assert s["n"] == 2 and s["state"] == "premalo"


def test_put_leg_matches_round_145():
    import math

    import pandas as pd

    from app.services import index_vrp as S

    idx = pd.bdate_range("2026-12-11", periods=80)
    px = pd.Series([100 + i * 0.1 for i in range(80)], index=idx)
    px.iloc[40:] = px.iloc[40:] * 0.9
    iv = pd.Series(20.0, index=idx)
    out = S.track(px, iv)
    c = out["closed"][0]
    prem = 0.4 * 0.93 * 0.20 * math.sqrt((pd.Timestamp(c["end"]) - pd.Timestamp(c["start"])).days / 365)
    assert abs(c["put_net_pct"] - (prem - max(0.0, 1 - c["s1"] / c["s0"]) - 0.001) * 100) < 1e-9
    assert out["open"]["put_breakeven"] < out["open"]["s0"]
    assert S.summary([{"closed": out["closed"]}], "put_net_pct")["n"] == len(out["closed"])
