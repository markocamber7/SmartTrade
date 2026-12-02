from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import DcaReminder, Instrument, Position, User
from app.services.portfolio import portfolio_view

router = APIRouter(prefix="/api/portfolio")


class PositionIn(BaseModel):
    symbol: str = Field(max_length=32)
    quantity: float = Field(gt=0)
    avg_price: float = Field(gt=0)
    note: str | None = Field(default=None, max_length=300)
    bought_at: datetime | None = None


class DcaIn(BaseModel):
    symbol: str = Field(max_length=32)
    amount: float = Field(gt=0)
    day_of_month: int = Field(ge=1, le=28)


@router.get("")
def get_portfolio(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    view = portfolio_view(db, user)
    view["dca"] = [
        {"id": d.id, "symbol": d.symbol, "amount": d.amount, "day_of_month": d.day_of_month, "active": d.active}
        for d in db.scalars(select(DcaReminder).where(DcaReminder.user_id == user.id))
    ]
    view["disclaimer"] = "Informativno, nije financijski savjet."
    return view


@router.post("/positions")
def add_position(body: PositionIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    sym = body.symbol.upper()
    if db.get(Instrument, sym) is None:
        raise HTTPException(404, "Nepoznat instrument")
    p = Position(
        user_id=user.id,
        symbol=sym,
        quantity=body.quantity,
        avg_price=body.avg_price,
        note=body.note,
        bought_at=body.bought_at,
    )
    db.add(p)
    db.commit()
    return {"id": p.id}


@router.delete("/positions/{pid}")
def delete_position(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    p = db.get(Position, pid)
    if p is None or p.user_id != user.id:
        raise HTTPException(404, "Nema pozicije")
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/dca")
def add_dca(body: DcaIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    d = DcaReminder(user_id=user.id, symbol=body.symbol.upper(), amount=body.amount, day_of_month=body.day_of_month)
    db.add(d)
    db.commit()
    return {"id": d.id}


@router.delete("/dca/{did}")
def delete_dca(did: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    d = db.get(DcaReminder, did)
    if d is None or d.user_id != user.id:
        raise HTTPException(404, "Nema podsjetnika")
    db.delete(d)
    db.commit()
    return {"ok": True}
