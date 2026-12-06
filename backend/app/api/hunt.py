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


@news_router.get("")
def news_bot_view(_: User = Depends(current_user)) -> dict:
    """Round 40: news bot (backtest of the 6 pre-registered rules, live paper signals)."""
    from app.services import news_bot

    return news_bot.view()


@router.get("")
def hunt_view(_: User = Depends(current_user)) -> dict:
    return HU.view()


@router.post("/run")
def hunt_run(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not user.is_admin:
        raise HTTPException(403, "Rundu pokreće samo admin (svaka ideja troši dio statističkog budžeta).")
    try:
        return HU.run_round(db)
    except OSError as exc:
        raise HTTPException(503, f"nema podataka: Binance nedostupan ({exc.__class__.__name__})") from None


@router.get("/export/{iid}", response_class=PlainTextResponse)
def hunt_export(iid: int, _: User = Depends(current_user)) -> str:
    code = HU.export(iid)
    if code is None:
        raise HTTPException(404, "Nema te ideje")
    return code
