"""Vijesti desk API: recommendations from news and fundamentals only (no technical analysis, no orders)."""

from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import current_user
from app.models import Instrument, User
from app.services import analysis as A
from app.services import news_desk as N

router = APIRouter(prefix="/api/news-desk")
NOTE = "Nije financijski savjet. Vijesti su javne i cijena ih često već sadrži."
LABEL = {"KUPI": "KUPI / ULOŽI", "DRZI": "DRŽI", "PRODAJ": "PRODAJ / IZBJEGAVAJ", "NEMA": "NEMA DOVOLJNO PODATAKA"}


def _fmt(v: float | None) -> str:
    return "nema podataka" if v is None else f"{v:+.1f}".replace(".", ",")


CARDS_S = 120  # the assessment of every element changes only with new news / prices (worker: every 5-10 min)
_CARDS: dict[int, tuple[float, list[dict], dict]] = {}
_LOCKS: dict[int, threading.Lock] = {}


def _cards(db: Session, user: User, macro: dict) -> tuple[list[dict], dict]:
    """Assessment of all watchlist elements (stored prices only), kept for CARDS_S per user; concurrent requests of
    the same user wait for one computation instead of repeating it."""
    hit = _CARDS.get(user.id)
    if hit and time.monotonic() - hit[0] < CARDS_S:
        return hit[1], hit[2]
    with _LOCKS.setdefault(user.id, threading.Lock()):
        hit = _CARDS.get(user.id)
        if hit and time.monotonic() - hit[0] < CARDS_S:
            return hit[1], hit[2]
        insts = list(
            db.scalars(select(Instrument).where(Instrument.in_watchlist.is_(True)).order_by(Instrument.asset_class))
        )
        cards = [N.assess(db, user, i, macro, fetch=False) for i in insts]
        stats = N.evaluate(db)
        _CARDS[user.id] = (time.monotonic(), cards, stats)
        return cards, stats


def forget_cards(user_id: int | None = None) -> None:
    if user_id is None:
        _CARDS.clear()
    else:
        _CARDS.pop(user_id, None)


@router.get("")
def desk(symbol: str = "EURUSD", user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    macro = N.macro_inputs(fetch=False)
    cards, stats = _cards(db, user, macro)
    sel = next((c for c in cards if c["symbol"] == symbol.upper()), None)
    if sel is None:
        inst = db.get(Instrument, symbol.upper())
        if inst is None:
            raise HTTPException(404, "Nepoznat instrument")
        sel = N.assess(db, user, inst, macro)
    ev = A._upcoming_high_impact(db, 48)
    sec_n = sum(1 for n in sel["news"] if "sec" in n["source"].lower() or "edgar" in n["source"].lower())
    s = get_settings()
    c = sel["components"]
    modules = [
        {
            "key": "macro",
            "label": "MAKRO",
            "value": f"{_fmt(c['macro'])} · {sel['macro_status']}"[:40],
            "state": "ok" if c["macro"] is not None else "nema",
        },
        {
            "key": "micro",
            "label": "MIKRO",
            "value": _fmt(c["micro"]) + (" · izvještaji/marža/dug" if c["micro"] is not None else ""),
            "state": "ok" if c["micro"] is not None else "nema",
        },
        {
            "key": "news",
            "label": "VIJESTI",
            "value": f"{sel['n_news']} povezanih · {sel['n_scored']} s tonom",
            "state": "ok" if sel["n_news"] else "nema",
        },
        {
            "key": "cot",
            "label": "COT",
            "value": _fmt(c.get("cot")) + " · CFTC" if c.get("cot") is not None else "nema ugovora / nije pročitan",
            "state": "ok" if c.get("cot") is not None else "nema",
        },
        {
            "key": "cal",
            "label": "KALENDAR",
            "value": ev.title[:34] if ev else "nema događaja (48 h)",
            "state": "upozorenje" if ev else "ok",
        },
        {
            "key": "reports",
            "label": "IZVJEŠTAJI",
            "value": f"SEC/EDGAR: {sec_n}" if s.sec_user_agent else "SEC_USER_AGENT nije postavljen",
            "state": "ok" if sec_n else "nema",
        },
        {
            "key": "sent",
            "label": "SENTIMENT",
            "value": _fmt(c["news"]),
            "state": "aktivno" if c["news"] is not None else "nema",
        },
        {
            "key": "guard",
            "label": "ČUVAR RIZIKA",
            "value": f"max {sel['allocation']['max_fraction'] * 100:.0f} % po poziciji",
            "state": "ok",
        },
    ]
    log = []
    for cd in cards:
        for n in cd["news"][:3]:
            log.append(
                {
                    "time": n["time"],
                    "symbol": cd["symbol"],
                    "title": n["title"],
                    "source": n["source"],
                    "url": n["url"],
                    "sentiment": n["sentiment"],
                    "meaning": n.get("meaning"),
                }
            )
    log.sort(key=lambda x: x["time"], reverse=True)
    return {
        "symbol": sel["symbol"],
        "selected": sel,
        "label": LABEL,
        "cards": [{k: v for k, v in cd.items() if k not in ("news",)} for cd in cards],
        "modules": modules,
        "radar": [{"axis": k.upper(), "v": c.get(k)} for k in ("macro", "micro", "news", "cot")],
        "log": log[:40],
        "stats": stats,
        "note": NOTE,
    }


@router.get("/brief")
def weekly(
    horizon: str = "swing", symbol: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """Tjedni presjek: last week, elements in focus (BUY / SELL) for intraday, swing or investing, calendar."""
    from app.services import weekly_brief as W

    return W.brief(db, user, horizon, symbol)


@router.get("/presjek")
def presjek(week: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Presjek tržišta for one week (default: this week), with the list of stored weeks."""
    from app.services import presjek as P

    doc = P.load(week) if week else P.current(db)
    if doc is None:
        raise HTTPException(404, "Za taj tjedan nema presjeka")
    return {**doc, "weeks": P.weeks()}


@router.get("/{symbol}")
def detail(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise HTTPException(404, "Nepoznat instrument")
    a = N.assess(db, user, inst)
    return {**a, "history": N.history(db, inst.symbol), "label": LABEL, "note": NOTE}


class WeightsIn(BaseModel):
    macro: float = Field(ge=0, le=1)
    micro: float = Field(ge=0, le=1)
    news: float = Field(ge=0, le=1)
    cot: float = Field(default=0.2, ge=0, le=1)


@router.put("/weights")
def weights(body: WeightsIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if body.macro + body.micro + body.news + body.cot <= 0:
        raise HTTPException(400, "Barem jedna težina mora biti > 0")
    user.news_weights = body.model_dump()
    db.commit()
    forget_cards(user.id)
    return N.weights_for(user)


@router.post("/run")
def run_now(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    out = N.run(db)
    forget_cards()
    return out
