"""Trader tools API: Time Machine, price alerts, tutor checklist, bull/bear debate, earnings, Congress filings."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import state
from app.core.db import get_db
from app.core.security import current_user
from app.models import Instrument, NewsItem, PriceAlert, TradeChecklist, User
from app.services import analysis as A
from app.services import sec_facts
from app.services import timemachine as TM
from app.services import tools as T
from app.services.market import get_series

router = APIRouter(prefix="/api/tools")


class TMIn(BaseModel):
    symbol: str = Field(max_length=32)
    direction: int | None = None
    entry: float | None = None
    stop: float | None = None
    target: float | None = None
    bars: int = Field(default=78, ge=6, le=288)
    n: int = Field(default=10_000, ge=100, le=20_000)


@router.post("/timemachine")
def timemachine(body: TMIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    sym = body.symbol.upper()
    if db.get(Instrument, sym) is None:
        raise HTTPException(404, "Nepoznat instrument")
    res = get_series(db, sym, "5m", 2000)
    if res.status != "ok" or len(res.candles) < 200:
        return {"status": "no_data", "message": "premalo 5-minutnih svijeća"}
    direction, entry, stop, target = body.direction, body.entry, body.stop, body.target
    src = "ručno"
    if None in (direction, entry, stop, target):
        an = A.analyse(db, user, sym)
        setup = an["risk"]["setup"]
        if not setup or setup.get("target") is None:
            return {"status": "no_data", "message": "nema postavke s ciljem; upiši ulaz, stop i cilj"}
        direction, entry, stop, target = setup["dir"], setup["entry"], setup["stop"], setup["target"]
        src = "signal" if setup["source"] == "signal" else "orijentacijski (1,5 × ATR, prva likvidnost)"
    if direction is None or entry is None or stop is None or target is None:
        return {"status": "no_data", "message": "nepotpuna postavka"}
    try:
        out = TM.simulate(
            res.candles, int(direction), float(entry), float(stop), float(target), bars=body.bars, n=body.n
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {
        "status": "ok",
        "symbol": sym,
        "is_demo": res.is_demo,
        "source": res.source,
        "setup_source": src,
        "direction": direction,
        "entry": entry,
        "stop": stop,
        "target": target,
        **out,
    }


class AlertIn(BaseModel):
    symbol: str = Field(max_length=32)
    condition: str = Field(pattern="^(above|below)$")
    price: float = Field(gt=0)
    note: str | None = Field(default=None, max_length=200)


def _alert(a: PriceAlert) -> dict:
    return {
        "id": a.id,
        "symbol": a.symbol,
        "condition": a.condition,
        "price": a.price,
        "note": a.note,
        "active": a.active,
        "triggered_at": a.triggered_at.isoformat() if a.triggered_at else None,
        "triggered_price": a.triggered_price,
        "created_at": a.created_at.isoformat(),
    }


@router.get("/alerts")
def alerts(symbol: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    q = select(PriceAlert).where(PriceAlert.user_id == user.id).order_by(PriceAlert.created_at.desc()).limit(200)
    if symbol:
        q = q.where(PriceAlert.symbol == symbol.upper())
    return {"items": [_alert(a) for a in db.scalars(q)]}


@router.post("/alerts")
def add_alert(body: AlertIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    sym = body.symbol.upper()
    if db.get(Instrument, sym) is None:
        raise HTTPException(404, "Nepoznat instrument")
    a = PriceAlert(user_id=user.id, symbol=sym, condition=body.condition, price=body.price, note=body.note, active=True)
    db.add(a)
    db.commit()
    return _alert(a)


@router.delete("/alerts/{aid}")
def del_alert(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = db.get(PriceAlert, aid)
    if a is None or a.user_id != user.id:
        raise HTTPException(404, "Nema alarma")
    db.delete(a)
    db.commit()
    return {"ok": True}


@router.get("/checklist/questions")
def questions(_: User = Depends(current_user)) -> dict:
    return {"questions": [{"key": k, "text": t} for k, t in T.QUESTIONS], "min_chars": T.MIN_ANSWER}


class ChecklistIn(BaseModel):
    symbol: str = Field(max_length=32)
    answers: dict[str, str]


@router.post("/checklist")
def checklist(body: ChecklistIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    sym = body.symbol.upper()
    if db.get(Instrument, sym) is None:
        raise HTTPException(404, "Nepoznat instrument")
    an = A.analyse(db, user, sym)
    row = T.save_checklist(db, user, sym, body.answers, an)
    return {"id": row.id, "ready": row.ready, "checks": row.checks}


@router.get("/checklist")
def checklists(symbol: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    q = (
        select(TradeChecklist)
        .where(TradeChecklist.user_id == user.id)
        .order_by(TradeChecklist.created_at.desc())
        .limit(50)
    )
    if symbol:
        q = q.where(TradeChecklist.symbol == symbol.upper())
    return {
        "items": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "ready": r.ready,
                "answers": r.answers,
                "checks": r.checks,
                "created_at": r.created_at.isoformat(),
            }
            for r in db.scalars(q)
        ]
    }


@router.get("/debate/{symbol}")
def debate(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    try:
        return T.debate(db, user, symbol.upper())
    except KeyError as exc:
        raise HTTPException(404, "Nepoznat instrument") from exc


@router.get("/earnings/{symbol}")
def earnings(symbol: str, _: User = Depends(current_user)) -> dict:
    return sec_facts.facts_for(symbol.upper(), fetch=False)


@router.get("/congress")
def congress(q: str | None = None, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    since = datetime.now(UTC) - timedelta(days=60)
    rows = db.scalars(
        select(NewsItem)
        .where(NewsItem.kind == "CONGRESS", NewsItem.published_at >= since)
        .order_by(NewsItem.published_at.desc())
        .limit(300)
    ).all()
    if q:
        rows = [r for r in rows if q.lower() in r.title.lower()]
    return {
        "items": [
            {"title": r.title, "url": r.url, "time": r.published_at.isoformat(), "source": r.source} for r in rows
        ],
        "status": state.get("congress_refresh", {"status": "još nije pročitano"}),
        "note": (
            "Javne objave (PTR) Zastupničkog doma SAD-a; transakcije su u PDF-u i prijavljuju se do 45 dana kasnije."
        ),
    }
