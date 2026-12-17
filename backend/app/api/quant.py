"""Laboratorij: Kvantitativne financije (/api/quant) and Fundamentalna analiza (/api/fundamental)."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.services import fundamental as FA
from app.services import quant as QS

router = APIRouter(prefix="/api/quant")
fa_router = APIRouter(prefix="/api/fundamental")

SYM = re.compile(r"^[A-Za-z0-9./_-]{2,20}$")


class PairIn(BaseModel):
    a: str = Field(min_length=2, max_length=20)
    b: str = Field(min_length=2, max_length=20)


def _check(sym: str) -> str:
    if not SYM.match(sym):
        raise HTTPException(400, f"Neispravan simbol: {sym}")
    return sym.upper().replace("/", "")


@router.get("")
def report(_: User = Depends(current_user)) -> dict:
    return QS.lab_report()


@router.post("/pairs")
def pair(body: PairIn, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a, b = _check(body.a), _check(body.b)
    if a == b:
        raise HTTPException(400, "Odaberi dva različita instrumenta")
    return QS.pair_report(db, a, b)


@router.get("/symbol/{symbol}")
def quant_symbol(symbol: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return QS.symbol_report(db, _check(symbol))


@router.get("/holding/{symbol}")
def holding(symbol: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return QS.holding(db, _check(symbol))


@router.get("/footprint/{symbol}")
def footprint(
    symbol: str,
    minutes: int = Query(60, ge=5, le=240),
    bar: int = Query(5, ge=1, le=60),
    _: User = Depends(current_user),
) -> dict:
    return QS.footprint(_check(symbol), minutes, bar)


@router.get("/walls/{symbol}")
def walls(symbol: str, _: User = Depends(current_user)) -> dict:
    return QS.walls(_check(symbol))


@router.get("/options/{currency}")
def options(currency: str, _: User = Depends(current_user)) -> dict:
    return QS.options_iv(currency[:3])


@fa_router.get("")
def fa_report(_: User = Depends(current_user)) -> dict:
    return FA.report()


@fa_router.post("/forecasts")
async def fa_forecasts(file: UploadFile = File(...), _: User = Depends(current_user)) -> dict:
    raw = await file.read()
    if len(raw) > 500_000:
        raise HTTPException(400, "Datoteka je prevelika (max 500 kB)")
    rows = FA.parse_forecasts(raw.decode("utf-8", errors="replace"))
    if not rows:
        raise HTTPException(400, "Nijedan redak nije prepoznat. Zaglavlje mora biti: date,actual,forecast[,event]")
    total = FA.save_forecasts(rows)
    return {"added": len(rows), "total": total}


@fa_router.post("/refresh")
def fa_refresh(_: User = Depends(current_user)) -> dict:
    return FA.live_update()


@fa_router.get("/symbol/{symbol}")
def fa_symbol(
    symbol: str, days: int = Query(14, ge=1, le=60), user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """Fundamental analysis of ONE element: macro, micro (company / coin), COT, news with summaries, verdict."""
    from app.core.config import get_settings
    from app.models import Instrument
    from app.services import cot as COT
    from app.services import news_desk as N
    from app.services import sec_facts

    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise HTTPException(404, "Nepoznat element")
    macro = N.macro_inputs(fetch=False)
    a = N.assess(db, user, inst, macro)
    _, mwhy = N.macro_score(inst.asset_class, inst.symbol, macro)
    _, miwhy, mi_demo = N.micro_score(db, inst.symbol)
    _, cwhy = COT.for_symbol(inst.symbol)
    sec = None
    if inst.asset_class == "stock":
        sec = sec_facts.facts_for(inst.symbol, fetch=bool(get_settings().sec_user_agent))
    news = []
    for n in N.linked_news(db, inst, days=days)[:40]:
        news.append(
            {
                "id": n.id,
                "time": n.published_at.isoformat(),
                "title": n.title,
                "summary": n.summary,
                "source": n.source,
                "url": n.url,
                "kind": n.kind,
                "impact": n.impact,
                "sentiment": N.sentiment(n.title, n.summary or "", inst.asset_class, inst.symbol),
                "meaning": N.explain(n.title, n.summary or "", inst.asset_class, inst.symbol),
                "is_demo": n.is_demo,
            }
        )
    return {
        **{
            k: a[k]
            for k in (
                "symbol",
                "name",
                "asset_class",
                "price",
                "change_1d",
                "is_demo",
                "components",
                "weights",
                "total",
                "rec",
                "confidence",
                "risks",
                "macro_status",
            )
        },
        "macro_why": mwhy,
        "micro_why": miwhy,
        "micro_demo": mi_demo,
        "cot_why": cwhy,
        "sec": sec,
        "news": news,
        "news_days": days,
        "history": N.history(db, inst.symbol, 10),
        "note": "Fundamenti i vijesti su javni i cijena ih često već sadrži. Informativno, nije financijski savjet.",
    }


@fa_router.get("/deep/{symbol}")
def fa_deep(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Dubinska analiza: makro (zašto), opcije (gdje), order flow (kada), statistika razina, sinteza."""
    from app.services import deep as D

    try:
        return D.deep(db, user, _check(symbol))
    except KeyError:
        raise HTTPException(404, "Nepoznat element") from None
