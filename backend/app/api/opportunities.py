"""Prilike API: opportunities across stocks, ETFs and crypto (including instruments the user does not follow)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.services import opportunities as O

router = APIRouter(prefix="/api/opportunities")
RULES = (
    "Dionice, ETF-ovi, indeksi i zlato/srebro: tehnički rezultat ≥ 70 (trend iznad SMA200/SMA50, zamah 3 mj.), "
    "za dionice fundamenti ≥ 60 "
    "kad postoji izvor, ocjena vijesti i fundamenata nije negativna. Kripto: zaključano pravilo dnevnog trenda "
    "otvorilo je novi long u zadnja 3 dana. Push samo za stvarne (ne DEMO) cijene, najviše 3 dnevno, isti simbol "
    "najviše jednom u 14 dana."
)


@router.get("")
def latest(user: User = Depends(current_user)) -> dict:
    return {
        **O.latest(),
        "rules": RULES,
        "notify": user.notify_opportunities,
        "validated": False,
        "note": "NEPOTVRĐENO. Nije financijski savjet. Vijesti su javne i cijena ih često već sadrži.",
    }


@router.post("/run")
def run_now(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return O.run(db)


class NotifyIn(BaseModel):
    notify: bool


@router.put("/settings")
def settings(body: NotifyIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    user.notify_opportunities = body.notify
    db.commit()
    return {"notify": user.notify_opportunities}
