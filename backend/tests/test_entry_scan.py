"""Entry on the lower timeframes: CISD, iFVG, CHoCH / BOS from closed candles (no network)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services import entry_scan as E
from app.services.providers.base import CandleDTO

T0 = datetime(2026, 12, 18, 8, 0, tzinfo=UTC)


def _c(rows, step=300):
    return [CandleDTO(T0 + timedelta(seconds=i * step), o, h, low, c, 0.0) for i, (o, h, low, c) in enumerate(rows)]


def test_ifvg_bearish_gap_closed_above_turns_bullish():
    rows = [(1.100, 1.101, 1.099, 1.0995)] * 15
    rows += [(1.0995, 1.1000, 1.0985, 1.0987), (1.0987, 1.0988, 1.0960, 1.0962), (1.0962, 1.0975, 1.0955, 1.0958)]
    rows += [(1.0958, 1.0990, 1.0957, 1.0989)]  # closes above the gap top (1.0985)
    ev = E.ifvgs(_c(rows))
    assert ev and ev[-1]["dir"] == 1 and ev[-1]["i"] == len(rows) - 1


def test_choch_after_downtrend():
    hl = [
        (10, 9, 9.2),
        (9.5, 8, 8.2),
        (9, 7, 7.5),
        (10, 8.5, 9.8),
        (9, 8, 8.1),
        (8.5, 7.5, 7.6),
        (8, 6, 6.2),
        (7, 5.5, 5.8),
        (8.5, 6.5, 8.4),
        (9, 7, 8.8),
        (9.5, 8, 9.4),
        (10.5, 9, 10.4),
    ]
    rows, prev = [], 9.5
    for h, low, c in hl:
        rows.append((1 + prev / 1000, 1 + h / 1000, 1 + low / 1000, 1 + c / 1000))
        prev = c
    ev = E.structure(_c(rows))
    assert [(e["kind"], e["dir"], e["i"]) for e in ev] == [("CHoCH", 1, 11)]  # the first break (down, i=6) has no prior
    rows.append((1.0104, 1.0106, 1.0098, 1.0099))
    rows.append((1.0099, 1.0100, 1.0050, 1.0052))  # close below the swing low → CHoCH down
    assert E.structure(_c(rows))[-1]["kind"] == "CHoCH"


def test_scan_tf_reports_cisd_with_age_and_text():
    rows = [(1.10 + 0.0001 * (i % 3), 1.1006, 1.0996, 1.1001) for i in range(12)]
    rows += [(1.1001, 1.1004, 1.0990, 1.1000)]  # sweeps the 10-candle low, body inside the previous candle
    rows += [(1.1000, 1.1012, 1.0999, 1.1010)]  # closes above the previous candle's high → CISD
    rows += [(1.1010, 1.1011, 1.1008, 1.1009)]
    items = E.scan_tf(_c(rows), "M5")
    cisd = next(x for x in items if x["kind"] == "CISD")
    assert cisd["dir"] == 1 and cisd["ago"] == 1 and cisd["text"] == "M5 bikovski CISD prije 1 svijeća"


def test_scan_goes_h1_to_m1_and_picks_first_entry_with_bias():
    rows = [(1.10 + 0.0001 * (i % 3), 1.1006, 1.0996, 1.1001) for i in range(12)]
    rows += [(1.1001, 1.1004, 1.0990, 1.1000), (1.1000, 1.1012, 1.0999, 1.1010), (1.1010, 1.1011, 1.1008, 1.1009)]
    m5 = _c(rows)
    now = (m5[-1].ts + timedelta(minutes=5)).timestamp()
    d = E.scan(None, "EURUSD", bias=1, now=now, frames={"M5": m5})
    assert [r["tf"] for r in d["rows"]] == ["H1", "M30", "M15", "M5", "M1"]
    assert d["rows"][0]["missing"] and not d["rows"][3]["missing"]
    assert d["pick"]["tf"] == "M5" and d["pick"]["kind"] == "CISD" and "Entry formiran" in d["verdict"]
    short = E.scan(None, "EURUSD", bias=-1, now=now, frames={"M5": m5})
    assert short["pick"] is None or short["pick"]["dir"] == -1
    assert E.scan(None, "EURUSD", bias=0, now=now, frames={"M5": m5})["verdict"].startswith("Bias nije jasan")


def test_forming_candle_is_ignored():
    rows = [(1.1, 1.1006, 1.0996, 1.1001)] * 20
    c = _c(rows)
    assert len(E.closed(c, 300, c[-1].ts.timestamp() + 10)) == 19


def test_entry_endpoint(client):
    d = client.get("/api/signals/entry/EURUSD").json()
    assert [r["tf"] for r in d["rows"]] == ["H1", "M30", "M15", "M5", "M1"] and "verdict" in d
    assert client.get("/api/signals/entry/NEPOSTOJI").status_code == 404


def test_no_fundamentals_key_means_no_demo_fundamentals(monkeypatch):
    """Real Twelve Data prices must not be tagged DEMO just because FINNHUB_API_KEY is missing."""
    from app.core.config import get_settings
    from app.services.scanner import fundamentals_provider

    s = get_settings()
    monkeypatch.setattr(s, "finnhub_api_key", "")
    monkeypatch.setattr(s, "data_mode", "auto")
    assert fundamentals_provider() is None
    monkeypatch.setattr(s, "data_mode", "demo")
    assert fundamentals_provider().is_demo
