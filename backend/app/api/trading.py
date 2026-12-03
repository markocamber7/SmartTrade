from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import current_user
from app.models import TradeSignal, User
from app.services import trading

router = APIRouter(prefix="/api/trading")


@router.get("/overview")
def overview(_: User = Depends(current_user)) -> dict:
    s = get_settings()
    return {
        "strategy": trading.strategy_overview(),
        "symbols": [x.strip() for x in s.trading_symbols.split(",") if x.strip()],
        "disclaimer": "Informativno, nije financijski savjet.",
    }


@router.get("/live/{symbol}")
def live(symbol: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return trading.live_view(db, symbol.upper())


@router.get("/signals")
def signals(limit: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(TradeSignal)
        .where(or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id))
        .order_by(TradeSignal.created_at.desc())
        .limit(min(limit, 200))
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "strategy": r.strategy,
                "strategy_id": r.strategy_id,
                "mine": r.user_id is not None,
                "symbol": r.symbol,
                "direction": r.direction,
                "phase": r.phase,
                "entry": r.entry,
                "stop": r.stop,
                "target": r.target,
                "rr": r.rr,
                "result_r": r.result_r,
                "validated": r.validated,
                "is_demo": r.is_demo,
                "source": r.data_source,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/history")
def history(
    offset: int = 0,
    limit: int = 30,
    symbol: str | None = None,
    period: str | None = None,
    _: User = Depends(current_user),
) -> dict:
    items = [dict(t, idx=i) for i, t in enumerate(trading.history())]
    if symbol:
        items = [t for t in items if t["symbol"] == symbol.upper()]
    if period:
        items = [t for t in items if t["period"] == period]
    items.sort(key=lambda t: -t["signal_time"])
    return {"total": len(items), "items": items[offset : offset + min(limit, 100)]}


@router.get("/history/{idx}/chart")
def history_chart(idx: int, _: User = Depends(current_user)) -> dict:
    out = trading.history_chart(idx)
    if out.get("status") != "ok" and "trade" not in out and out.get("message") is None:
        raise HTTPException(404, "Nema tradea")
    return out


@router.get("/trend")
def trend(_: User = Depends(current_user)) -> dict:
    from app.services import trend as trend_service

    return trend_service.view()


@router.get("/crypto-trend")
def crypto_trend(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services import crypto_trend as ct

    return ct.view(db)


@router.get("/forward")
def forward(_: User = Depends(current_user)) -> dict:
    from app.services import forward as fw

    return fw.view()
