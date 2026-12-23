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
# The API process also sets this: a series that already has stored candles is returned at once and refreshed in a
# background thread (the next request sees the new candles). Only a series with nothing stored is fetched inline.
BACKGROUND_REFRESH = False
WARM_KEY = "warm_queue"
_BG_KEYS: set[tuple[str, str]] = set()
_BG_LOCK = __import__("threading").Lock()


def _refresh_in_background(symbol: str, timeframe: str, limit: int, max_age_s: int | None) -> None:
    """Fetch one stale series on its own thread and session (at most one refresh per series at a time)."""
    import threading

    key = (symbol, timeframe)
    with _BG_LOCK:
        if key in _BG_KEYS:
            return
        _BG_KEYS.add(key)

    def run() -> None:
        from app.core.db import session_factory

        try:
            with session_factory()() as db:
                get_series(db, symbol, timeframe, limit, max_age_s=max_age_s, _inline=True)
        except Exception as exc:  # noqa: BLE001  (a background refresh must never crash the process)
            _last_error[key] = str(exc)[:200]
        finally:
            with _BG_LOCK:
                _BG_KEYS.discard(key)

    threading.Thread(target=run, name=f"refresh-{symbol}-{timeframe}", daemon=True).start()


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
    now = datetime.now(UTC)
    for sym, tf in todo:
        failed_at = _last_attempt.get((sym, tf)) if (sym, tf) in _last_error else None
        if failed_at and now - failed_at < _ATTEMPT_COOLDOWN * 6:
            done[f"{sym}/{tf}"] = "čeka (izvor je nedavno odbio)"  # every page view re-queues it; do not spend calls
            continue
        res = get_series(db, sym, tf, 500 if tf != "1d" else 400, force=True)
        done[f"{sym}/{tf}"] = res.status
    return {"fetched": len(todo), "left": len(rest), "status": done}


_last_attempt: dict[tuple[str, str], datetime] = {}
_last_error: dict[tuple[str, str], str] = {}

# A chart that is open needs its last (forming) candle refreshed; background jobs do not (Twelve Data free tier:
# 800 calls/day). Seconds after which an open chart asks for fresh candles, per timeframe.
LIVE_MAX_AGE = {"1m": 60, "5m": 60, "15m": 120, "30m": 120, "1h": 300, "4h": 300, "1d": 900}


def _fetched_key(symbol: str, timeframe: str) -> str:
    return f"fetched:{symbol}:{timeframe}"


def _fetched_at(symbol: str, timeframe: str) -> datetime | None:
    from app.core import state

    v = state.get(_fetched_key(symbol, timeframe))
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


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
        delete(Candle).where(Candle.symbol == symbol, Candle.timeframe == timeframe, Candle.ts >= lo, Candle.ts <= hi),
        execution_options={"synchronize_session": "fetch"},  # rows of an earlier fetch may be in this session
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
    db: Session,
    symbol: str,
    timeframe: str = "1d",
    limit: int = 400,
    fetch_if_stale: bool = True,
    max_age_s: int | None = None,
    force: bool = False,
    _inline: bool = False,
) -> SeriesResult:
    """Stored candles, refreshed from the live source when stale. max_age_s (an open chart): also refresh when the
    last fetch is older than that, so the forming candle follows the market. force: fetch now (worker queue)."""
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
    now = datetime.now(UTC)
    if force or not rows:
        stale = True
    else:
        old = now - _as_utc(rows[-1].ts) > timedelta(seconds=step * 2 + 3600)  # no new candle (or market closed)
        if not old and max_age_s is None:
            stale = False
        else:  # ask the source again only if nobody fetched this series recently (shared by API and worker)
            if old:  # no new candle: market closed (night, weekend, holiday) or the source lags
                limit_s = 1800 if max_age_s is not None else (6 * 3600 if timeframe == "1d" else 3600)
            else:
                limit_s = max(max_age_s, 300) if is_slow(prov) else max_age_s  # an open chart on a rationed source
            got = _fetched_at(symbol, timeframe)
            stale = got is None or now - got > timedelta(seconds=limit_s)
    key = (symbol, timeframe)
    # after a failure wait before trying again; after a success the freshness rules above decide
    cooldown = _ATTEMPT_COOLDOWN * (6 if is_slow(prov) else 1)  # a rationed source: 1 h after a failure
    recently_tried = (
        not force and key in _last_error and now - _last_attempt.get(key, datetime.min.replace(tzinfo=UTC)) < cooldown
    )
    if stale and not recently_tried and is_slow(prov) and (not fetch_if_stale or DEFER_SLOW_FETCH):
        queue_warm(symbol, timeframe)  # the worker fetches it within a minute or two (job "warm_queue")
    elif stale and fetch_if_stale and not recently_tried and rows and BACKGROUND_REFRESH and not (force or _inline):
        _last_attempt[key] = now  # serve what is stored now; the request never waits on the network
        _refresh_in_background(symbol, timeframe, limit, max_age_s)
    elif stale and fetch_if_stale and not recently_tried:
        _last_attempt[key] = now
        try:
            fetched = prov.get_candles(symbol, timeframe, limit, inst.provider_symbol)
            upsert_candles(db, symbol, timeframe, fetched, prov.name)
            _last_error.pop(key, None)
            from app.core import state

            state.put(_fetched_key(symbol, timeframe), now.isoformat())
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
    from app.services.providers.base import BULK

    out = {}
    token = BULK.set(True)  # a source with a small daily allowance keeps part of it for signals and charts
    try:
        for inst in db.scalars(select(Instrument)):
            # a series that just failed waits out its cooldown (earlier it was retried every 5 minutes, which used up
            # the Twelve Data free tier of 800 calls a day within hours)
            res = get_series(db, inst.symbol, "1d", 400)
            out[inst.symbol] = res.status if not res.is_demo else "demo"
    finally:
        BULK.reset(token)
    return out


def instrument_view(
    db: Session,
    inst: Instrument,
    favorites: set[str],
    benchmark: list[float] | None,
    with_candles: bool = False,
    fetch: bool = True,
) -> dict:
    """fetch=False: stored candles only (lists of many instruments must not wait on a rate-limited source)."""
    res = get_series(db, inst.symbol, "1d", 400, fetch_if_stale=fetch)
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
