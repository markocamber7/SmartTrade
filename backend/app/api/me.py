from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.security import current_user
from app.models import User

router = APIRouter(prefix="/api")

DISCLAIMER = "Informativno, nije financijski savjet."


@router.get("/me")
def me(user: User = Depends(current_user)) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "plan": user.plan,
        "is_admin": user.is_admin,
        "timezone": user.timezone,
        "quiet_start": user.quiet_start,
        "quiet_end": user.quiet_end,
        "push_max_per_hour": user.push_max_per_hour,
        "account_size": user.account_size,
        "account_currency": user.account_currency,
        "disclaimer": DISCLAIMER,
    }
