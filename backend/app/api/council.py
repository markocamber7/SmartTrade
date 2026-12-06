"""Vijeće 7 agenata (/api/council): jedna preporuka UZMI/PRESKOČI po signalu, bez naloga (krug 39)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import User
from app.services import council as CO

router = APIRouter(prefix="/api/council")


@router.get("")
def council_view(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return CO.view(db, user)
