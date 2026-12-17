"""Lov na strategije (/api/hunt): runde ideja, sito trening → validacija → test, pobjednici papirnato (krug 38)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.services import hunt as HU

router = APIRouter(prefix="/api/hunt")
news_router = APIRouter(prefix="/api/news-bot")
qt_router = APIRouter(prefix="/api/qt")
donchian_router = APIRouter(prefix="/api/donchian")
orderflow_router = APIRouter(prefix="/api/orderflow")
carry_router = APIRouter(prefix="/api/carry")


@carry_router.get("")
def carry_view(_: User = Depends(current_user)) -> dict:
    """Round 59 (passed backtest): funding carry signals and paper tracking. Never orders."""
    from app.services import funding_carry

    return funding_carry.view()


@orderflow_router.get("")
def orderflow_view(_: User = Depends(current_user)) -> dict:
    """Round 44: order flow research report and the live-only paper model E."""
    from app.services import orderflow44

    return orderflow44.view()


@donchian_router.get("")
def donchian_view(_: User = Depends(current_user)) -> dict:
    """Round 45: reproduced Donchian trend rules: reproduction, my instruments, paper signals (NEPOTVRĐENO)."""
    from app.services import donchian_ref

    return donchian_ref.view()


@qt_router.get("")
def qt_view(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Quarterly Theory bot: state per cycle, what happened, what QT expects, signals (NEPOTVRĐENO)."""
    from app.services import qt_bot

    return qt_bot.view(db)


@qt_router.get("/market/{symbol}")
def qt_market(symbol: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """QT state of any element the user searches for (same cycle reading; its signal is not paper-tracked)."""
    from fastapi import HTTPException

    from app.models import Instrument
    from app.services import qt_bot

    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise HTTPException(404, "Nepoznat element")
    st = qt_bot.market_state(db, inst.symbol)
    return {**st, "tracked": inst.symbol in qt_bot.MARKETS}


@news_router.get("")
def news_bot_view(_: User = Depends(current_user)) -> dict:
    """Round 40: news bot (backtest of the 6 pre-registered rules, live paper signals)."""
    from app.services import news_bot

    return news_bot.view()


FAMILIES = ("base", "ict")


def _fam(family: str) -> str:
    if family not in FAMILIES:
        raise HTTPException(404, "Nepoznata obitelj")
    return family


@router.get("")
def hunt_view(family: str = "base", _: User = Depends(current_user)) -> dict:
    return HU.view(_fam(family))


@router.post("/run")
def hunt_run(family: str = "base", user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not user.is_admin:
        raise HTTPException(403, "Rundu pokreće samo admin (svaka ideja troši dio statističkog budžeta).")
    try:
        return HU.run_round(db, family=_fam(family))
    except OSError as exc:
        raise HTTPException(503, f"nema podataka: Binance nedostupan ({exc.__class__.__name__})") from None


@router.get("/export/{iid}", response_class=PlainTextResponse)
def hunt_export(iid: int, family: str = "base", _: User = Depends(current_user)) -> str:
    code = HU.export(iid, _fam(family))
    if code is None:
        raise HTTPException(404, "Nema te ideje")
    return code
