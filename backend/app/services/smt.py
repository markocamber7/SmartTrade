"""SMT check for any signal: does the correlated market confirm or diverge at the signal time?

Long: the market swept the low of the previous `LOOKBACK` bars inside the last `RECENT` bars while its pair did not
(or the reverse) → bullish SMT divergence. Short mirrors it on highs. Real candles only; DEMO gives "nema podataka".
A check shown next to the signal; it does not change the strategy's tested rules (NEPOTVRĐENO as a filter).
"""

from __future__ import annotations

import time
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

PEERS = {
    "EURUSD": "GBPUSD",
    "GBPUSD": "EURUSD",
    "AUDUSD": "NZDUSD",
    "NZDUSD": "AUDUSD",
    "XAUUSD": "XAGUSD",
    "XAGUSD": "XAUUSD",
    "US500": "US100",
    "US100": "US500",
    "US30": "US500",
    "BTCUSDT": "ETHUSDT",
    "ETHUSDT": "BTCUSDT",
}
LOOKBACK, RECENT = 20, 5
TFS = {"5m", "15m", "1h", "4h", "1d"}
_CACHE: dict[tuple[str, str], tuple[float, pd.DataFrame | None, str]] = {}


def _bars(db: Session, symbol: str, tf: str) -> tuple[pd.DataFrame | None, str]:
    from app.services.live_bars import frame

    hit = _CACHE.get((symbol, tf))
    if hit and time.monotonic() - hit[0] < 60:
        return hit[1], hit[2]
    df, src = frame(db, symbol, tf, 1500 if tf != "1d" else 400)
    _CACHE[(symbol, tf)] = (time.monotonic(), df, src)
    return df, src


def divergence(a: pd.DataFrame, b: pd.DataFrame, t: pd.Timestamp, side: str) -> dict[str, Any]:
    """Pure part (tested): compare the two markets on the bars up to and including `t`."""
    a, b = a[a.index <= t], b[b.index <= t]
    if len(a) < LOOKBACK + RECENT or len(b) < LOOKBACK + RECENT:
        return {"status": "nema podataka", "text": "premalo svijeća prije signala"}

    def swept(x: pd.DataFrame) -> bool:
        prior, recent = x.iloc[-(LOOKBACK + RECENT) : -RECENT], x.iloc[-RECENT:]
        if side == "long":
            return bool(recent["low"].min() < prior["low"].min())
        return bool(recent["high"].max() > prior["high"].max())

    sa, sb = swept(a), swept(b)
    word = "dno" if side == "long" else "vrh"
    if sa != sb:
        who = "tržište" if sa else "par"
        return {
            "status": "potvrđen",
            "text": f"{'bikovski' if side == 'long' else 'medvjeđi'} SMT: {who} je probio {word} zadnjih {LOOKBACK} "
            f"svijeća, a drugi nije",
        }
    if sa and sb:
        return {"status": "nije", "text": f"oba su probila {word}: nema divergencije"}
    return {"status": "nije", "text": f"nijedan nije probio {word} zadnjih {LOOKBACK} svijeća"}


def check(db: Session, symbol: str, side: str, ts: int, tf: str) -> dict[str, Any]:
    peer = PEERS.get(symbol.upper())
    tf = tf if tf in TFS else "15m"
    base = {"symbol": symbol.upper(), "peer": peer, "tf": tf}
    if peer is None:
        return {**base, "status": "nema para", "text": f"za {symbol} nema SMT para"}
    a, src = _bars(db, symbol.upper(), tf)
    b, src_b = _bars(db, peer, tf)
    if a is None or b is None:
        return {**base, "status": "nema podataka", "text": src if a is None else src_b}
    out = divergence(a, b, pd.Timestamp(ts, unit="s", tz="UTC"), side)
    return {**base, **out, "source": src}
