"""Market data service: fetch through providers, store candles, build watchlist rows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Candle, Favorite, Instrument
from app.services.providers.base import TIMEFRAME_SECONDS, CandleDTO, ProviderUnavailable
from app.services.providers.registry import choose_provider
from app.services.risk import score_risk

_ATTEMPT_COOLDOWN = timedelta(minutes=10)
# The API process sets this: rate-limited sources (Twelve Data: 8 calls/min) are never fetched inside a web request
# (a list of 70 instruments would take ~10 minutes). The request uses stored candles and queues the symbol; the worker
# fetches it within a few minutes (job "warm_queue").
DEFER_SLOW_FETCH = False
WARM_KEY = "warm_queue"


def is_slow(prov) -> bool:
    t = getattr(prov, "throttle", None)
    return bool(t is not None and getattr(t, "min_interval_s", 0) >= 1.0)


def queue_warm(symbol: str, timeframe: str) -> None:
    from app.core import state

    q = state.get(WARM_KEY) or []
    if [symbol, timeframe] not in q:
        q.append([symbol, timeframe])
        state.put(WARM_KEY, q[-200:])


def process_warm_queue(db: Session, max_items: int = 12) -> dict:
    """Worker job: fetch the series that web requests asked for (rate limits respected by the provider throttle)."""
    from app.core import state

    q = state.get(WARM_KEY) or []
    todo, rest = q[:max_items], q[max_items:]
    state.put(WARM_KEY, rest)
    done = {}
    for sym, tf in todo:
        _last_attempt.pop((sym, tf), None)
        res = get_series(db, sym, tf, 500 if tf != "1d" else 400)
        done[f"{sym}/{tf}"] = res.status
    return {"fetched": len(todo), "left": len(rest), "status": done}


_last_attempt: dict[tuple[str, str], datetime] = {}
_last_error: dict[tuple[str, str], str] = {}


@dataclass
class SeriesResult:
    symbol: str
    candles: list[CandleDTO]
    source: str
    is_demo: bool
    status: str  # ok | no_data
    message: str = ""


def asset_class_map(db: Session) -> dict[str, str]:
    return {i.symbol: i.asset_class for i in db.scalars(select(Instrument))}


def upsert_candles(db: Session, symbol: str, timeframe: str, candles: list[CandleDTO], source: str) -> int:
    if not candles:
        return 0
    lo, hi = candles[0].ts, candles[-1].ts
    db.execute(
        delete(Candle).where(Candle.symbol == symbol, Candle.timeframe == timeframe, Candle.ts >= lo, Candle.ts <= hi)
    )
    db.add_all(
        Candle(
            symbol=symbol,
            timeframe=timeframe,
            ts=c.ts,
            open=c.open,
            high=c.high,
            low=c.low,
            close=c.close,
            volume=c.volume,
            source=source,
        )
        for c in candles
    )
    db.commit()
    return len(candles)


def stored_candles(db: Session, symbol: str, timeframe: str, limit: int) -> list[Candle]:
    rows = db.scalars(
        select(Candle)
        .where(Candle.symbol == symbol, Candle.timeframe == timeframe)
        .order_by(Candle.ts.desc())
        .limit(limit)
    ).all()
    return list(reversed(rows))


def _as_utc(ts: datetime) -> datetime:
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


def get_series(
    db: Session, symbol: str, timeframe: str = "1d", limit: int = 400, fetch_if_stale: bool = True
) -> SeriesResult:
    inst = db.get(Instrument, symbol)
    if inst is None:
        return SeriesResult(symbol, [], "none", False, "no_data", "Nepoznat instrument")
    choice = choose_provider(symbol, inst.asset_class, asset_classes=asset_class_map(db))
    prov = choice.provider
    if prov is None:
        return SeriesResult(symbol, [], "none", False, "no_data", choice.reason)
    if prov.is_demo:
        return SeriesResult(symbol, prov.get_candles(symbol, timeframe, limit), "demo", True, "ok", choice.reason)
    if getattr(prov, "direct", False):
        try:
            return SeriesResult(
                symbol, prov.get_candles(symbol, timeframe, limit), prov.name, False, "ok", choice.reason
            )
        except ProviderUnavailable as exc:
            return SeriesResult(symbol, [], prov.name, False, "no_data", str(exc))

    rows = stored_candles(db, symbol, timeframe, limit)
    step = TIMEFRAME_SECONDS[timeframe]
    stale = not rows or datetime.now(UTC) - _as_utc(rows[-1].ts) > timedelta(seconds=step * 2 + 3600)
    key = (symbol, timeframe)
    now = datetime.now(UTC)
    recently_tried = now - _last_attempt.get(key, datetime.min.replace(tzinfo=UTC)) < _ATTEMPT_COOLDOWN
    if stale and fetch_if_stale and not recently_tried and DEFER_SLOW_FETCH and is_slow(prov):
        queue_warm(symbol, timeframe)
    elif stale and fetch_if_stale and not recently_tried:
        _last_attempt[key] = now
        try:
            fetched = prov.get_candles(symbol, timeframe, limit, inst.provider_symbol)
            upsert_candles(db, symbol, timeframe, fetched, prov.name)
            _last_error.pop(key, None)
            rows = stored_candles(db, symbol, timeframe, limit)
        except ProviderUnavailable as exc:
            _last_error[key] = str(exc)
    if not rows and key in _last_error:
        return SeriesResult(symbol, [], prov.name, False, "no_data", f"Izvor nedostupan: {_last_error[key]}")
    if not rows:
        msg = "dohvaća se (pričekaj par minuta)" if DEFER_SLOW_FETCH and is_slow(prov) else "Nema podataka"
        return SeriesResult(symbol, [], prov.name, False, "no_data", msg)
    candles = [CandleDTO(_as_utc(r.ts), r.open, r.high, r.low, r.close, r.volume) for r in rows]
    return SeriesResult(symbol, candles, rows[-1].source, False, "ok")


def refresh_watchlist_candles(db: Session) -> dict:
    """Worker job: refresh daily candles of all instruments from live sources."""
    out = {}
    for inst in db.scalars(select(Instrument)):
        _last_attempt.pop((inst.symbol, "1d"), None)
        res = get_series(db, inst.symbol, "1d", 400)
        out[inst.symbol] = res.status if not res.is_demo else "demo"
    return out


def instrument_view(
    db: Session,
    inst: Instrument,
    favorites: set[str],
    benchmark: list[float] | None,
    with_candles: bool = False,
) -> dict:
    res = get_series(db, inst.symbol, "1d", 400)
    closes = [c.close for c in res.candles]
    view: dict = {
        "symbol": inst.symbol,
        "name": inst.name,
        "asset_class": inst.asset_class,
        "currency": inst.currency,
        "is_favorite": inst.symbol in favorites,
        "is_demo": res.is_demo,
        "source": res.source,
        "status": res.status,
        "message": res.message,
        "price": closes[-1] if closes else None,
        "change_1d": (closes[-1] / closes[-2] - 1) if len(closes) >= 2 else None,
        "sparkline": closes[-30:],
        "as_of": res.candles[-1].ts.isoformat() if res.candles else None,
    }
    if res.status == "ok":
        bench = None if inst.symbol == "SPY" else benchmark
        risk = score_risk(closes, [c.volume for c in res.candles], inst.asset_class, bench)
        view["risk"] = risk.to_dict()
    else:
        view["risk"] = None
    if with_candles:
        view["candles"] = [
            {"time": int(c.ts.timestamp()), "open": c.open, "high": c.high, "low": c.low, "close": c.close}
            for c in res.candles
        ]
    return view


def favorites_for(db: Session, user_id: int) -> set[str]:
    return set(db.scalars(select(Favorite.symbol).where(Favorite.user_id == user_id)))


def benchmark_closes(db: Session) -> list[float] | None:
    res = get_series(db, "SPY", "1d", 400)
    return [c.close for c in res.candles] if res.status == "ok" else None
