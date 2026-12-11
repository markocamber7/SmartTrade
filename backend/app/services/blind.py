"""Round 34: blind dry-run test of the user (docs/EXPERIMENTS.md, "Krug 34").

The server picks a random intraday market and weekday and signs (user, symbol, start) with an HMAC. A replay trade
counts as blind only when it carries that signed tag and was entered within 4 days of the start. R is net of costs.
"""

from __future__ import annotations

import hashlib
import hmac
import random
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np

from app.core.config import get_settings
from app.services import history as H

MIN_N = 50
MAX_DAYS = 4
PREFIX = "izazov:slijepo:"


def _key() -> bytes:
    return hashlib.sha256(("blind-test:" + get_settings().api_token).encode()).digest()


def sign(user_id: int, symbol: str, around: int) -> str:
    return hmac.new(_key(), f"{user_id}:{symbol}:{around}".encode(), hashlib.sha256).hexdigest()[:20]


def start(db: Any, user_id: int, rng: random.Random | None = None) -> dict:
    rng = rng or random.Random()
    ms = [m for m in H.markets(db)["markets"] if m.get("intraday") and m.get("available", True)]
    if not ms:
        return {"status": "no_data", "message": "nema tržišta s unutardnevnim podacima"}
    m = rng.choice(ms)
    a = datetime.fromisoformat(m["start"]).replace(tzinfo=UTC) + timedelta(days=14)
    e = (datetime.fromisoformat(m["end"]).replace(tzinfo=UTC) if m.get("end") else datetime.now(UTC)) - timedelta(
        days=5
    )
    while True:
        d = a + timedelta(seconds=rng.random() * max((e - a).total_seconds(), 86400))
        if d.weekday() < 5:
            break
    around = int(datetime(d.year, d.month, d.day, 6, tzinfo=UTC).timestamp())
    sym = m["symbol"]
    sid = f"slijepo:{sym}:{around}:{sign(user_id, sym, around)}"
    return {"status": "ok", "id": sid, "title": "Slijepi test", "symbol": sym, "tf": "M15", "around": around}


def is_blind(user_id: int, symbol: str, time: int, tags: list[str] | None) -> bool:
    for t in tags or []:
        if not t.startswith(PREFIX):
            continue
        try:
            sym, around_s, sig = t[len(PREFIX) :].split(":")
            around = int(around_s)
        except ValueError:
            return False
        ok_sig = hmac.compare_digest(sig, sign(user_id, sym, around))
        return bool(ok_sig and sym == symbol.upper() and around - 86400 <= time <= around + MAX_DAYS * 86400)
    return False


def cost_r(symbol: str, entry: float, stop: float) -> float:
    """Round-trip cost in R (spread + slippage of the lab cost model; crypto 0.18 % of price)."""
    from engine.costs import COSTS, CRYPTO_COST

    risk = abs(entry - stop)
    if risk <= 0:
        return 0.0
    c = COSTS.get(symbol.upper())
    if c is None or c is CRYPTO_COST:
        rt = CRYPTO_COST.round_trip * entry  # proportional (crypto, and any market without a lab cost model)
    else:
        rt = c.round_trip
    return float(rt / risk)


def stats(rows: list[Any]) -> dict:
    from engine.stats import p_value_positive_mean

    rs = [
        float(t.outcome["r"]) - cost_r(t.symbol, t.entry, t.stop)
        for t in rows
        if (t.outcome or {}).get("blind") and (t.outcome or {}).get("r") is not None
    ]
    n = len(rs)
    arr = np.array(rs, float)
    mean = float(arr.mean()) if n else None
    p = float(p_value_positive_mean(arr)) if n >= 2 else None
    wins, losses = arr[arr > 0].sum(), -arr[arr < 0].sum()
    pf = float(wins / losses) if n and losses > 0 else None
    win = float((arr > 0).mean()) if n else None
    if n < MIN_N:
        state, text = "premalo", f"{n}/{MIN_N} slijepih tradeova. Do 50 rezultat je slučajnost."
    elif (mean or 0) > 0 and (p or 1) < 0.05:
        state, text = (
            "prolaz",
            "Prednost izmjerena na 50+ slijepih tradeova (Ø neto R > 0, p < 0,05). Ponovi na idućih 50.",
        )
    else:
        state, text = "pad", "Na 50+ slijepih tradeova prednost nije izmjerena (kriterij unaprijed zapisan)."
    return {
        "round": 34,
        "n": n,
        "min_n": MIN_N,
        "mean_r": mean,
        "sum_r": float(arr.sum()) if n else 0.0,
        "win": win,
        "pf": pf,
        "p": p,
        "state": state,
        "text": text,
        "suspicious": bool(n >= 20 and (win or 0) > 0.7 and (pf or 0) > 2),
        "criteria": "≥ 50 slijepih tradeova, Ø neto R > 0, p < 0,05 (krug 34, zapisano prije prvog tradea)",
        "equity": np.cumsum(arr).round(3).tolist() if n else [],
    }
