"""Agentski stol (/api/agents): Bik, Medvjed, Risk manager, Sudac + papirnato mjerenje (krug 28)."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.services import agents as AG

router = APIRouter(prefix="/api/agents")
SYM = re.compile(r"^[A-Za-z0-9./_-]{2,20}$")


@router.get("")
def agents_report(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return AG.report(db, user)


@router.get("/tools")
def agents_tools(_: User = Depends(current_user)) -> dict:
    """Round 37: the 16 GitHub projects from the user's screenshots — what was tested and what it showed."""
    from app.services import ai_tools

    return ai_tools.view()


@router.get("/{symbol}")
def agents_symbol(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if not SYM.match(symbol):
        raise HTTPException(400, f"Neispravan simbol: {symbol}")
    try:
        return AG.for_symbol(db, user, symbol.upper().replace("/", ""))
    except KeyError:
        raise HTTPException(404, "Nepoznat element") from None
