"""Round 116 G1: paper tracking of Grok's Supertrend(10, 3) + EMA200 rule on 1h crypto candles. Signals + push only.

Rule (unchanged from lab/aibots116.py): on each closed 1h candle, long when the Supertrend direction flips up and the
close is above EMA200, short when it flips down below EMA200; exit at the close when the direction flips back or the
close crosses the Supertrend line. Fee 0.1 % per side. Backtest 2021-2026 (BTC, ETH, SOL, BNB): n 2779, +0.28 % net
per trade, p 0.0105 — but only +0.13 % (p 0.12) when filled one candle later, and almost all profit came from 2021.
NEPOTVRĐENO, weak and fragile evidence.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

CATEGORY = "SUPERTREND_1H"
URL = "/tocnost"
FORWARD_START = "2026-12-11T00:00:00"
BINANCE = "https://data-api.binance.vision/api/v3/klines"
COINS = {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT", "BNB": "BNBUSDT"}
PERIOD, MULT, EMA = 10, 3.0, 200
FEE = 0.001
MIN_N = 100
BACKTEST = {"all": 0.28, "next_open": 0.13}  # % net per trade, round 116
RULE = (
    "Satne svijeće (UTC). LONG na zatvaranju kad Supertrend(10, 3) okrene gore i cijena je iznad EMA200; SHORT kad "
    "okrene dolje ispod EMA200. Izlaz na zatvaranju kad Supertrend okrene natrag ili cijena prijeđe njegovu liniju. "
    "Short zahtijeva perpetual (funding nije uračunat)."
)


def supertrend(df: pd.DataFrame, period: int = PERIOD, mult: float = MULT) -> tuple[np.ndarray, np.ndarray]:
    """Supertrend exactly as in the proposed bot (SMA ATR, its own band loop)."""
    h, lo, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - lo, (h - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean().to_numpy()
    hl2 = ((h + lo) / 2).to_numpy()
    up, dn = hl2 + mult * atr, hl2 - mult * atr
    cc = c.to_numpy()
    n = len(cc)
    st, d = np.full(n, np.nan), np.zeros(n, dtype=int)
    for i in range(period, n):
        if i == period:
            st[i], d[i] = up[i], 1
            continue
        if cc[i] > st[i - 1]:
            d[i] = 1
        elif cc[i] < st[i - 1]:
            d[i] = -1
        else:
            d[i] = d[i - 1]
        if d[i] == 1:
            st[i] = max(dn[i], st[i - 1]) if d[i - 1] == 1 else dn[i]
        else:
            st[i] = min(up[i], st[i - 1]) if d[i - 1] == -1 else up[i]
    return st, d


def track(df: pd.DataFrame, forward_start: str = FORWARD_START) -> dict[str, Any]:
    if len(df) < EMA + PERIOD + 2:
        return {"status": "nema podataka", "closed": []}
    st, d = supertrend(df)
    ema = df["close"].ewm(span=EMA, adjust=False).mean().to_numpy()
    c, t = df["close"].to_numpy(), df.index
    start = pd.Timestamp(forward_start)
    closed: list[dict[str, Any]] = []
    pos: dict[str, Any] | None = None
    for i in range(PERIOD + 1, len(c)):
        if pos is not None:
            side = pos["side"]
            if (side == 1 and (d[i] == -1 or c[i] < st[i])) or (side == -1 and (d[i] == 1 or c[i] > st[i])):
                g = c[i] / pos["entry"] - 1 if side == 1 else pos["entry"] / c[i] - 1
                closed.append({**pos, "exit_time": str(t[i]), "exit": float(c[i]), "net_pct": (g - 2 * FEE) * 100})
                pos = None
        if pos is None and t[i] >= start:
            if d[i - 1] == -1 and d[i] == 1 and c[i] > ema[i]:
                pos = {"side": 1, "entry_time": str(t[i]), "entry": float(c[i])}
            elif d[i - 1] == 1 and d[i] == -1 and c[i] < ema[i]:
                pos = {"side": -1, "entry_time": str(t[i]), "entry": float(c[i])}
    last = len(c) - 1
    return {
        "status": "ok",
        "time": str(t[last]),
        "price": float(c[last]),
        "ema200": float(ema[last]),
        "supertrend": float(st[last]),
        "direction": int(d[last]),
        "open": pos,
        "closed": closed,
    }


def fetch(sym: str, now: datetime | None = None, get: Any = None) -> pd.DataFrame:
    """Last 1000 *closed* 1h candles (the still-forming candle is dropped)."""
    get = get or (lambda url, params: requests.get(url, params=params, timeout=30).json())
    k = get(BINANCE, {"symbol": sym, "interval": "1h", "limit": 1000})
    df = pd.DataFrame([[x[0], *map(float, x[1:5])] for x in k], columns=["t", "open", "high", "low", "close"])
    df.index = pd.to_datetime(df.pop("t"), unit="ms")
    now_ts = pd.Timestamp(now or datetime.now(UTC))
    now_ts = now_ts.tz_convert("UTC").tz_localize(None) if now_ts.tzinfo else now_ts
    return df[df.index + pd.Timedelta(hours=1) <= now_ts]


def summary(markets: list[dict[str, Any]]) -> dict[str, Any]:
    x = np.array([tr["net_pct"] for m in markets for tr in m.get("closed", [])], float)
    n = len(x)
    out: dict[str, Any] = {"n": n}
    if n:
        out.update(mean_pct=float(x.mean()), win=float((x > 0).mean()), sum_pct=float(x.sum()))
    p = None
    if n >= 2 and x.std(ddof=1) > 0:
        z = x.mean() / (x.std(ddof=1) / math.sqrt(n))
        p = 0.5 * math.erfc(z / math.sqrt(2))
    out["p"] = p
    if n < MIN_N:
        out["state"] = "premalo"
        out["text"] = f"{n}/{MIN_N} zatvorenih tradeova. Do tada je rezultat slučajnost, ne dokaz."
    elif out["mean_pct"] > 0 and p is not None and p < 0.05:
        out["state"] = "prolaz"
        out["text"] = "Forward test potvrđuje backtest (Ø > 0, p < 0,05). I dalje bez automatskih naloga."
    elif out["mean_pct"] <= 0:
        out["state"] = "pad"
        out["text"] = f"Forward Ø ≤ 0 nakon {MIN_N} tradeova: pravilo ne radi uživo."
    else:
        out["state"] = "nejasno"
        out["text"] = "Ø > 0, ali još nije značajno; praćenje se nastavlja."
    return out


def run(now: datetime | None = None, get: Any = None) -> dict[str, Any]:
    markets = []
    for coin, sym in COINS.items():
        try:
            st = track(fetch(sym, now, get))
        except (requests.RequestException, KeyError, ValueError, TypeError) as exc:
            st = {"status": f"nedostupno: {exc}"[:120], "closed": []}
        markets.append({"symbol": coin, "source": "Binance 1h", **st})
    return {
        "round": 116,
        "rule": RULE,
        "forward_start": FORWARD_START,
        "criteria": f"prolaz: ≥ {MIN_N} tradeova, Ø neto > 0, p < 0,05",
        "backtest_mean_pct": BACKTEST,
        "markets": markets,
        "summary": summary(markets),
        "updated_at": datetime.now(UTC).isoformat(),
    }


def _px(v: float | None) -> str:
    return "—" if v is None else f"{v:,.2f}"


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for m in data.get("markets", []):
        if m.get("status") != "ok":
            continue
        sym, op = m["symbol"], m.get("open")
        if op and op["entry_time"] == m["time"]:
            side = "LONG" if op["side"] == 1 else "SHORT"
            out.append(
                (
                    f"st1h:in:{sym}:{op['entry_time']}",
                    f"NEPOTVRĐENO · {sym} Supertrend 1h: {side}",
                    f"{sym} satna svijeća {m['time']} UTC zatvorila na {_px(m['price'])}; Supertrend okrenuo "
                    f"{'gore' if op['side'] == 1 else 'dolje'}, EMA200 {_px(m['ema200'])}. Stop/izlaz: linija "
                    f"{_px(m['supertrend'])}. Papirnato, bez naloga. Slab dokaz.",
                )
            )
        for tr in m.get("closed", []):
            out.append(
                (
                    f"st1h:close:{sym}:{tr['entry_time']}",
                    f"{sym} Supertrend 1h zatvoren: {tr['net_pct']:+.2f} %",
                    f"{_px(tr['entry'])} → {_px(tr['exit'])} ({tr['entry_time']} → {tr['exit_time']}), neto.",
                )
            )
    return out


def _file():  # noqa: ANN202
    return out_dir() / "supertrend_1h.json"


def run_and_notify(db: Session) -> dict:
    data = run()
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=1, default=str))
    msgs = messages(data)
    sent = 0
    for u in db.scalars(select(User)):
        for key, title, body in msgs:
            sent += notify(db, u, CATEGORY, title, body, url=URL, dedup_key=key) == "sent"
    return {"markets": len(data["markets"]), "messages": len(msgs), "sent": sent, "n": data["summary"]["n"]}


def view() -> dict:
    f = _file()
    if not f.exists():
        return {"status": "čeka", "message": "Radnik još nije pokrenuo praćenje (svaki sat).", "markets": []}
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
