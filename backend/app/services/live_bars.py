"""Closed candles straight from the configured live source (never DEMO), as a pandas frame for signal jobs."""

from __future__ import annotations

import pandas as pd
from sqlalchemy.orm import Session


def frame(db: Session, symbol: str, tf: str, count: int) -> tuple[pd.DataFrame | None, str]:
    """(UTC-indexed OHLC frame, source name) or (None, reason). Only closed candles; DEMO is refused."""
    from app.models import Instrument
    from app.services.market import asset_class_map
    from app.services.providers.base import TIMEFRAME_SECONDS, ProviderUnavailable
    from app.services.providers.registry import choose_provider

    inst = db.get(Instrument, symbol)
    if inst is None:
        return None, "nepoznat instrument"
    prov = choose_provider(symbol, inst.asset_class, asset_classes=asset_class_map(db)).provider
    if prov is None or prov.is_demo:
        return None, "nema podataka (nema live izvora; DEMO se ne broji)"
    from app.services import market

    if market.BACKGROUND_REFRESH or (market.DEFER_SLOW_FETCH and market.is_slow(prov)):
        # API process: never wait on the network (Twelve Data allows 8 calls a minute); stored candles now,
        # refreshed in the background or by the worker queue
        res = market.get_series(db, symbol, tf, count)
        if res.status != "ok":
            return None, (res.message or "nema podataka")[:120]
        rows = res.candles
    else:
        try:
            rows = prov.get_candles(symbol, tf, count, inst.provider_symbol)
        except ProviderUnavailable as exc:
            return None, f"izvor nedostupan: {exc}"[:120]
    if not rows:
        return None, "nema podataka"
    df = pd.DataFrame(
        [(c.ts, c.open, c.high, c.low, c.close) for c in rows], columns=["t", "open", "high", "low", "close"]
    ).set_index("t")
    df.index = pd.DatetimeIndex(df.index).tz_convert("UTC")
    step = TIMEFRAME_SECONDS.get(tf)
    if step:  # only closed candles: drop a bucket that is still forming
        df = df[df.index + pd.Timedelta(seconds=step) <= pd.Timestamp.now(tz="UTC")]
    return df[~df.index.duplicated()].sort_index(), prov.name
