"""Round 36: paper (forward) tracking of strategy A on H4 — the locked round-35 code on fresh data. Never trades.

Data: Binance public H1 (BTCUSDT, ETHUSDT) and OANDA H1 bid (FX, gold, US indices; only with OANDA_API_KEY).
H4 bars are built from H1 with the same resample() as the backtest (17:00 New York alignment); only closed bars.
Every run recomputes the whole forward period from WARMUP_START, so the journal cannot be edited by hand.
"""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.spec5 import common as C
from lab.spec5 import donchian

KEY = "spec5_donchian_h4"
NAME = "A Trend Following · Donchian H4 (krug 36)"
FORWARD_START = pd.Timestamp("2026-12-05", tz="UTC")  # locked in docs/EXPERIMENTS.md round 36
WARMUP_START = pd.Timestamp("2025-12-05", tz="UTC")
MIN_N = 100
BACKTEST = {"mean_r": 0.104, "oos_mean_r": 0.132}
CRYPTO = ["BTCUSDT", "ETHUSDT"]
OANDA = {"EURUSD": "EUR_USD", "GBPUSD": "GBP_USD", "XAUUSD": "XAU_USD", "US500": "SPX500_USD", "US100": "NAS100_USD"}
UA = {"User-Agent": "SmartTrade-forward-test/0.1"}


def binance_h1(sym: str, start: pd.Timestamp, client: httpx.Client) -> pd.DataFrame:
    rows: list[list[Any]] = []
    t = int(start.timestamp() * 1000)
    while True:
        r = client.get(
            "https://data-api.binance.vision/api/v3/klines",
            params={"symbol": sym, "interval": "1h", "limit": 1000, "startTime": t},
        )
        r.raise_for_status()
        part = r.json()
        if not part:
            break
        rows += part
        t = part[-1][0] + 3_600_000
        if len(part) < 1000:
            break
        time.sleep(0.1)
    now_ms = int(datetime.now(UTC).timestamp() * 1000)
    rows = [k for k in rows if k[6] < now_ms]  # closed candles only
    idx = pd.to_datetime([k[0] for k in rows], unit="ms", utc=True)
    return pd.DataFrame(
        {c: [float(k[i]) for k in rows] for c, i in (("open", 1), ("high", 2), ("low", 3), ("close", 4))}, index=idx
    )


def oanda_h1(inst: str, start: pd.Timestamp, key: str, client: httpx.Client) -> pd.DataFrame:
    base = (
        "https://api-fxpractice.oanda.com"
        if os.environ.get("OANDA_ACCOUNT_ENV", "practice") == "practice"
        else "https://api-fxtrade.oanda.com"
    )
    rows: list[dict[str, Any]] = []
    t = start
    while True:
        r = client.get(
            f"{base}/v3/instruments/{inst}/candles",
            headers={"Authorization": f"Bearer {key}"},
            params={"granularity": "H1", "price": "B", "from": t.isoformat(), "count": 5000},
        )
        r.raise_for_status()
        cs = [c for c in r.json().get("candles", []) if c.get("complete")]
        if not cs:
            break
        rows += cs
        last = pd.Timestamp(cs[-1]["time"].replace("Z", "")[:19], tz="UTC")
        if len(cs) < 4999 or last <= t:
            break
        t = last + pd.Timedelta(hours=1)
        time.sleep(0.1)
    idx = pd.to_datetime([c["time"].replace("Z", "")[:19] for c in rows], utc=True)
    df = pd.DataFrame({k: [float(c["bid"][k[0]]) for c in rows] for k in ("open", "high", "low", "close")}, index=idx)
    return df[~df.index.duplicated()].sort_index()


def h4_from_h1(h1: pd.DataFrame, now: pd.Timestamp) -> pd.DataFrame:
    """Same H4 grid as the backtest (resample, 17:00 NY rollover); drops the still-forming H4 bar."""
    from engine.data import resample

    df = resample(h1, "H4")
    return df[pd.DatetimeIndex(df["close_time"]) <= now].dropna(subset=["open", "high", "low", "close"])


def track(sym: str, h4: pd.DataFrame, cfg: dict[str, Any]) -> dict[str, Any]:
    """Run the locked strategy; keep only what happened from FORWARD_START (signal-bar close time)."""
    res = donchian.backtest(h4, sym, dict(cfg["donchian"]), cfg)
    start = int(FORWARD_START.timestamp())
    closed = [t for t in res["trades"] if t["signal_time"] >= start and t["exit_reason"] != "kraj podataka"]
    op = res["open"] if res["open"] and res["open"]["signal_time"] >= start else None
    pend = res["pending"]
    pending = None
    if pend is not None and pend.time >= start:
        pending = {
            "direction": "long" if pend.direction > 0 else "short",
            "signal_time": pend.time,
            "entry_est": pend.entry_est,
            "sl_est": pend.sl_est,
            "atr": pend.atr,
            "reason": pend.reason,
        }
    last = h4.iloc[-1] if len(h4) else None
    return {
        "symbol": sym,
        "status": "ok",
        "last_bar_close": str(h4["close_time"].iloc[-1]) if last is not None else None,
        "price": float(last["close"]) if last is not None else None,
        "open": None if op is None else {**op, "direction": "long" if op["direction"] > 0 else "short"},
        "pending": pending,
        "closed": [
            {
                k: t[k]
                for k in (
                    "direction",
                    "signal_time",
                    "entry_time",
                    "exit_time",
                    "entry",
                    "exit",
                    "sl_initial",
                    "net_r",
                    "exit_reason",
                    "reason",
                )
            }
            for t in closed
        ],
    }


def summarize(markets: list[dict[str, Any]]) -> dict[str, Any]:
    r = np.array([t["net_r"] for m in markets for t in m.get("closed", [])], dtype=float)
    n = len(r)
    mean = float(r.mean()) if n else None
    p = p_value_positive_mean(r) if n >= 2 else None
    if n < MIN_N:
        state, text = "premalo", f"{n}/{MIN_N} zatvorenih tradeova — prije {MIN_N} nema zaključka."
    elif mean is not None and mean > 0 and p is not None and p < 0.05:
        state, text = "prolaz", f"Forward prošao: Ø {mean:+.3f} R, p {p:.4f} (i dalje bez automatskog izvršavanja)."
    else:
        state, text = "pad", f"Forward nije prošao: Ø {(mean or 0):+.3f} R, p {(p or 1):.3f} → strategija se gasi."
    return {
        "n": n,
        "mean_r": mean,
        "sum_r": float(r.sum()) if n else 0.0,
        "win": float((r > 0).mean()) if n else None,
        "p": p,
        "state": state,
        "text": text,
        "open": sum(1 for m in markets if m.get("open")),
        "pending": sum(1 for m in markets if m.get("pending")),
    }


def run(oanda_key: str = "", client: httpx.Client | None = None, now: pd.Timestamp | None = None) -> dict[str, Any]:
    cfg = C.load_config()
    now = now or pd.Timestamp.now(tz="UTC")
    own = client is None
    client = client or httpx.Client(timeout=60, headers=UA)
    markets: list[dict[str, Any]] = []
    try:
        for sym in CRYPTO:
            try:
                markets.append(track(sym, h4_from_h1(binance_h1(sym, WARMUP_START, client), now), cfg))
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                markets.append({"symbol": sym, "status": f"nema podataka: {exc}"[:160]})
        for sym, inst in OANDA.items():
            if not oanda_key:
                markets.append(
                    {
                        "symbol": sym,
                        "status": "nema podataka: čeka OANDA_API_KEY (besplatni practice račun, samo čitanje)",
                    }
                )
                continue
            try:
                markets.append(track(sym, h4_from_h1(oanda_h1(inst, WARMUP_START, oanda_key, client), now), cfg))
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                markets.append({"symbol": sym, "status": f"nema podataka: {exc}"[:160]})
    finally:
        if own:
            client.close()
    return {
        "key": KEY,
        "name": NAME,
        "forward_start": FORWARD_START.isoformat(),
        "updated_at": datetime.now(UTC).isoformat(),
        "rule": "H4: EMA50 > EMA200, close > EMA50 i > najviši high zadnjih 20 svijeća → LONG (short obrnuto). Ulaz na "
        "otvaranju sljedeće H4 svijeće, SL 2 × ATR(14), zatim trailing 2 × ATR od najvišeg high-a; bez TP-a.",
        "criteria": f"≥ {MIN_N} zatvorenih tradeova, Ø neto R > 0, p < 0,05 (krug 36, zapisano prije prvog signala)",
        "backtest": BACKTEST,
        "summary": summarize(markets),
        "markets": markets,
    }
