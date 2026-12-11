from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import NewsItem, User
from app.services.scanner import latest_results, run_scanner

router = APIRouter(prefix="/api/investments")


@router.get("")
def investments(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    items = latest_results(db)
    if not items:
        items = run_scanner(db)
    big = db.scalar(select(NewsItem).where(NewsItem.kind == "BIG_NEWS").order_by(NewsItem.published_at.desc()))
    return {
        "big_news": None
        if big is None
        else {
            "title": big.title,
            "source": big.source,
            "url": big.url,
            "published_at": big.published_at.isoformat(),
            "is_demo": big.is_demo,
        },
        "items": items,
        "any_demo": any(i["is_demo"] for i in items),
        "disclaimer": "Informativno, nije financijski savjet.",
    }


@router.post("/scan")
def scan(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {"items": run_scanner(db)}
