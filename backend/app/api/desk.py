"""Desktop control-room API (status bar, ticker, overview, lab, curves, signal desk, instrument analysis, chart)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import ChartDrawing, SetupReview, TradeSignal, User
from app.services import analysis as A
from app.services import desk as D

router = APIRouter(prefix="/api/desk")


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return D.status(db, user)


@router.get("/ticker")
def ticker(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {"items": D.ticker(db)}


@router.get("/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return D.overview(db, user)


@router.get("/lab")
def lab(_: User = Depends(current_user)) -> dict:
    return D.lab_view()


@router.get("/curves")
def curves(_: User = Depends(current_user)) -> dict:
    return D.curves()


@router.get("/signals")
def signals(symbol: str = "EURUSD", user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    try:
        return D.desk(db, user, symbol.upper())
    except KeyError as exc:
        raise HTTPException(404, "Nepoznat instrument") from exc


@router.get("/analysis/{symbol}")
def analysis(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    try:
        return A.analyse(db, user, symbol.upper())
    except KeyError as exc:
        raise HTTPException(404, "Nepoznat instrument") from exc


@router.get("/chart/{symbol}")
def chart(
    symbol: str,
    tf: str = "M15",
    source: str = "live",
    around: int | None = None,
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    if source not in ("live", "histdata"):
        raise HTTPException(400, "source: live | histdata")
    try:
        return D.chart(db, symbol.upper(), tf.upper(), source, around)
    except KeyError as exc:
        raise HTTPException(404, "Nepoznat instrument") from exc
    except ValueError as exc:
        raise HTTPException(400, "Nepoznat timeframe") from exc


class DrawingsIn(BaseModel):
    data: list = Field(default_factory=list, max_length=500)


@router.get("/drawings/{symbol}")
def get_drawings(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    row = db.scalars(
        select(ChartDrawing).where(ChartDrawing.user_id == user.id, ChartDrawing.symbol == symbol.upper())
    ).first()
    return {"symbol": symbol.upper(), "data": row.data if row else []}


@router.put("/drawings/{symbol}")
def put_drawings(
    symbol: str, body: DrawingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    row = db.scalars(
        select(ChartDrawing).where(ChartDrawing.user_id == user.id, ChartDrawing.symbol == symbol.upper())
    ).first()
    if row is None:
        row = ChartDrawing(user_id=user.id, symbol=symbol.upper(), data=body.data)
        db.add(row)
    else:
        row.data = body.data
        row.updated_at = datetime.now(UTC)
    db.commit()
    return {"symbol": symbol.upper(), "data": row.data}


class ReviewIn(BaseModel):
    symbol: str = Field(max_length=32)
    timeframe: str = Field(max_length=8)
    element: str = Field(max_length=32)
    element_time: int | None = None
    verdict: str = Field(pattern="^(klopi|ne_klopi)$")
    note: str | None = Field(default=None, max_length=500)


@router.post("/reviews")
def add_review(body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r = SetupReview(user_id=user.id, **{**body.model_dump(), "symbol": body.symbol.upper()})
    db.add(r)
    db.commit()
    return {"id": r.id}


@router.get("/reviews")
def reviews(symbol: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    q = select(SetupReview).where(SetupReview.user_id == user.id).order_by(SetupReview.created_at.desc()).limit(200)
    if symbol:
        q = q.where(SetupReview.symbol == symbol.upper())
    rows = db.scalars(q).all()
    agree = sum(1 for r in rows if r.verdict == "klopi")
    return {
        "items": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "timeframe": r.timeframe,
                "element": r.element,
                "element_time": r.element_time,
                "verdict": r.verdict,
                "note": r.note,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "agreement": (agree / len(rows)) if rows else None,
    }


class AccountIn(BaseModel):
    account_size: float = Field(gt=0, le=1e9)
    account_currency: str = Field(pattern="^(EUR|USD)$")


@router.put("/account")
def account(body: AccountIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    user.account_size = body.account_size
    user.account_currency = body.account_currency
    db.commit()
    return {"account_size": user.account_size, "account_currency": user.account_currency}


@router.get("/journal")
def journal(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services import forward as FW

    rows = db.scalars(select(TradeSignal).order_by(TradeSignal.created_at.desc()).limit(100)).all()
    closed = [r.result_r for r in rows if r.result_r is not None]
    fw = FW.view()
    return {
        "guard": A.risk_today(db),
        "account": user.account_size,
        "account_currency": user.account_currency,
        "signals": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "direction": r.direction,
                "phase": r.phase,
                "entry": r.entry,
                "stop": r.stop,
                "target": r.target,
                "rr": r.rr,
                "result_r": r.result_r,
                "is_demo": r.is_demo,
                "validated": r.validated,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "closed_n": len(closed),
        "closed_sum_r": sum(closed) if closed else 0.0,
        "paper": {"meta": fw.get("meta", {}), "summary": fw.get("summary", {}), "trades": fw.get("trades", [])[-100:]},
        "limits": {"per_trade": 0.01, "reduced": 0.005, "daily": 0.02, "weekly": 0.05, "pause_after_losses": 3},
    }
