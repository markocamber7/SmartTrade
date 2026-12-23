"""MT5 demo bridge: read-only data ingest (shared-secret header) and status."""

from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException

from app.core.config import get_settings
from app.core.security import current_user
from app.models import User
from app.services import mt5_data

router = APIRouter(prefix="/api/mt5", tags=["mt5"])


@router.post("/ingest")
def ingest(payload: dict[str, Any] = Body(...), x_ingest_token: str = Header(default="")) -> dict:
    expected = get_settings().mt5_ingest_token
    if not expected:
        raise HTTPException(503, "MT5_INGEST_TOKEN nije postavljen u .env — primanje MT5 podataka je isključeno")
    if not hmac.compare_digest(x_ingest_token.encode(), expected.encode()):
        raise HTTPException(401, "pogrešan token")
    try:
        return mt5_data.ingest(payload)
    except mt5_data.IngestError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/status")
def status(_: User = Depends(current_user)) -> dict:
    return mt5_data.status()
