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
        who = "tržište je probilo" if sa else "par je probio"
        return {
            "status": "potvrđen",
            "swept": "a" if sa else "b",
            "text": f"{'bikovski' if side == 'long' else 'medvjeđi'} SMT: {who} {word} zadnjih {LOOKBACK} "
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


# every correlated market an element is compared with for "SMT right now" (agent desk); the signal check keeps PEERS
PEER_GROUPS = {
    "EURUSD": ["GBPUSD", "AUDUSD"],
    "GBPUSD": ["EURUSD"],
    "AUDUSD": ["NZDUSD", "EURUSD"],
    "NZDUSD": ["AUDUSD"],
    "XAUUSD": ["XAGUSD"],
    "XAGUSD": ["XAUUSD"],
    "US500": ["US100", "US30"],
    "US100": ["US500", "US30"],
    "US30": ["US500", "US100"],
    "BTCUSDT": ["ETHUSDT"],
    "ETHUSDT": ["BTCUSDT"],
}
NOW_TFS = ("15m", "1h", "4h")


def now_scan(db: Session, symbol: str) -> dict[str, Any]:
    """Is an SMT divergence forming now between `symbol` and any correlated market (15m, 1h, 4h; both sides)?"""
    sym = symbol.upper()
    peers = PEER_GROUPS.get(sym) or ([PEERS[sym]] if sym in PEERS else [])
    if not peers:
        return {"symbol": sym, "peers": [], "found": [], "checked": [], "text": f"za {sym} nema SMT para"}
    now = pd.Timestamp.now(tz="UTC")
    found, checked = [], []
    for tf in NOW_TFS:
        a, src = _bars(db, sym, tf)
        for peer in peers:
            b, _ = _bars(db, peer, tf)
            if a is None or b is None:
                checked.append({"peer": peer, "tf": tf, "status": "nema podataka"})
                continue
            st = "nije"
            for side in ("long", "short"):
                d = divergence(a, b, now, side)
                if d["status"] == "potvrđen":
                    st = "potvrđen"
                    x, y = (sym, peer) if d["swept"] == "a" else (peer, sym)
                    text = (
                        f"{'bikovski' if side == 'long' else 'medvjeđi'} SMT: {x} je probio "
                        f"{'dno' if side == 'long' else 'vrh'} zadnjih {LOOKBACK} svijeća, a {y} nije"
                    )
                    found.append({"peer": peer, "tf": tf, "side": side, "text": text, "source": src})
                elif d["status"] == "nema podataka" and st != "potvrđen":
                    st = "nema podataka"
            checked.append({"peer": peer, "tf": tf, "status": st})
    return {
        "symbol": sym,
        "peers": peers,
        "found": found,
        "checked": checked,
        "text": "SMT se formira" if found else "trenutno nema SMT divergencije",
        "note": f"Zadnjih {RECENT} svijeća protiv {LOOKBACK} prije. Stvarne svijeće; DEMO = nema podataka. "
        "SMT je dodatna provjera, kao filtar nije zasebno testiran.",
    }
