"""Zdravlje sustava: worker jobs, alerts, backups."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import admin_user, audit, current_user
from app.models import User
from app.services import ops

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("")
def system(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    v = ops.system_view(db)
    if not user.is_admin:
        v["backups"] = []
    v["is_admin"] = user.is_admin
    return v


@router.post("/backup")
def backup_now(user: User = Depends(admin_user), db: Session = Depends(get_db)) -> dict:
    res = ops.backup(db)
    audit(db, user, "backup", {"datoteka": res["file"]})
    return res
