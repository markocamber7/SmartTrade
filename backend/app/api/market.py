from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import current_user
from app.models import Favorite, Instrument, User
from app.services.market import benchmark_closes, favorites_for, get_series, instrument_view
from app.services.providers.registry import live_providers

router = APIRouter(prefix="/api")


@router.get("/watchlist")
def watchlist(all: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    favs = favorites_for(db, user.id)
    bench = benchmark_closes(db)
    insts = db.scalars(select(Instrument).order_by(Instrument.asset_class, Instrument.symbol)).all()
    items = [instrument_view(db, i, favs, bench) for i in insts if all or i.in_watchlist or i.symbol in favs]
    items.sort(key=lambda x: (not x["is_favorite"], x["asset_class"], x["symbol"]))
    return {"items": items, "any_demo": any(i["is_demo"] for i in items)}


@router.get("/instruments/{symbol}")
def instrument_detail(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise HTTPException(404, "Nepoznat instrument")
    return instrument_view(db, inst, favorites_for(db, user.id), benchmark_closes(db), with_candles=True)


@router.get("/candles/{symbol}")
def candles(
    symbol: str,
    tf: str = "1d",
    limit: int = 300,
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    if tf not in {"5m", "15m", "1h", "4h", "1d"}:
        raise HTTPException(400, "Nepodržan timeframe")
    res = get_series(db, symbol.upper(), tf, min(limit, 2000))
    return {
        "symbol": res.symbol,
        "timeframe": tf,
        "status": res.status,
        "is_demo": res.is_demo,
        "source": res.source,
        "message": res.message,
        "candles": [
            {"time": int(c.ts.timestamp()), "open": c.open, "high": c.high, "low": c.low, "close": c.close}
            for c in res.candles
        ],
    }


@router.post("/favorites/{symbol}")
def add_favorite(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    symbol = symbol.upper()
    if db.get(Instrument, symbol) is None:
        raise HTTPException(404, "Nepoznat instrument")
    if symbol not in favorites_for(db, user.id):
        db.add(Favorite(user_id=user.id, symbol=symbol))
        db.commit()
    return {"symbol": symbol, "is_favorite": True}


@router.delete("/favorites/{symbol}")
def remove_favorite(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    fav = db.scalar(select(Favorite).where(Favorite.user_id == user.id, Favorite.symbol == symbol.upper()))
    if fav:
        db.delete(fav)
        db.commit()
    return {"symbol": symbol.upper(), "is_favorite": False}


@router.get("/favorites")
def list_favorites(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {"symbols": sorted(favorites_for(db, user.id))}


@router.get("/sources")
def sources(_: User = Depends(current_user)) -> dict:
    s = get_settings()
    return {
        "data_mode": s.data_mode,
        "market": [p.name for p in live_providers(s)],
        "keys": {
            "twelvedata": bool(s.twelvedata_api_key),
            "oanda": bool(s.oanda_api_key),
            "finnhub": bool(s.finnhub_api_key),
            "fmp": bool(s.fmp_api_key),
            "fred": bool(s.fred_api_key),
            "newsapi": bool(s.newsapi_api_key),
            "anthropic": bool(s.anthropic_api_key),
            "vapid": bool(s.vapid_public_key and s.vapid_private_key),
            "sec_user_agent": bool(s.sec_user_agent),
        },
    }
