from datetime import datetime

import numpy as np
import pandas as pd

from app.services import tsmom_weekly as S
from lab import tsmom119 as L


def _daily(n: int = 400, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.03, n)))
    idx = pd.date_range("2025-01-06", periods=n, freq="1D")  # Monday
    return pd.DataFrame({"open": c, "high": c, "low": c, "close": c}, index=idx)


def test_matches_lab_rule():
    d = _daily()
    lab = L.rule(S.weekly(d), "M1").dropna()
    app = pd.DataFrame(S.track(d, forward_start="2000-01-01")["weeks"])
    app.index = pd.to_datetime(app.week_end)
    common = lab.index.intersection(app.index)[1:]  # first week: lab has no prior position
    assert len(common) > 40
    assert np.allclose(app.loc[common, "net_pct"].to_numpy(), lab.loc[common, "net"].to_numpy() * 100)


def test_partial_week_dropped_and_signal():
    d = _daily()
    last_sunday = d.index[d.index.day_of_week == 6][-1]
    cut = d[d.index <= last_sunday + pd.Timedelta(days=3)]
    out = S.track(cut)
    assert out["week_end"] == str(last_sunday.date())
    w = cut["close"][cut.index <= last_sunday]
    ret = w.iloc[-1] / w.iloc[-8] - 1
    assert out["signal"] == ("DRŽI" if ret > 0 else "GOTOVINA")
    assert S.track(d.iloc[:10])["status"] == "nema podataka"


def test_forward_filter_and_fetch_drops_forming_day():
    d = _daily()
    assert S.track(d, forward_start=str((d.index[-1] + pd.Timedelta(days=30)).date()))["weeks"] == []
    t0 = int(pd.Timestamp("2026-12-08").value // 10**6)
    k = [[t0 + i * 86_400_000, "1", "1", "1", str(1 + i)] for i in range(3)]
    df = S.fetch("BTCUSDT", now=datetime(2026, 12, 10, 12), get=lambda url, params: k)
    assert list(df.index.strftime("%Y-%m-%d")) == ["2026-12-08", "2026-12-09"]


def test_messages_and_summary():
    m = {"symbol": "BTC", "status": "ok", "week_end": "2026-12-20", "ret7_pct": 3.2, "close": 60000.0, "signal": "DRŽI"}
    msgs = S.messages({"markets": [m]})
    assert msgs[0][0] == "tsmom:BTC:2026-12-20" and "DRŽI" in msgs[0][1]
    assert S.messages({"markets": [{**m, "week_end": "2026-12-06"}]}) == []
    s = S.summary([{"weeks": [{"week_end": "a", "net_pct": 1.0}, {"week_end": "b", "net_pct": -0.5}]}])
    assert s["n"] == 2 and s["state"] == "premalo"
