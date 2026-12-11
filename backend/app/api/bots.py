"""Trading Bot screen and the unified signal feed (Signali). Read-only: signals and paper results, never orders."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import TradeSignal, User

router = APIRouter(prefix="/api")

PHASE_STATE = {
    "order_ready": "signal",
    "zone_touched": "signal",
    "trigger": "signal",
    "filled": "otvoren",
    "tp": "zatvoren",
    "sl": "zatvoren",
    "time": "zatvoren",
    "closed": "zatvoren",
    "expired": "isteklo",
}


@router.get("/bots")
def bots(_: User = Depends(current_user)) -> dict:
    from app.services.bots import overview

    return overview()


@router.get("/bots/{key}")
def bot(key: str, _: User = Depends(current_user)) -> dict:
    from app.services.bots import overview

    for b in overview()["bots"]:
        if b["key"] == key:
            return b
    raise HTTPException(404, "Nepoznat bot")


def _signal_row(s: TradeSignal) -> dict[str, Any]:
    from app.services.notifier import SIGNAL_SOURCES

    meta = s.meta or {}
    if s.strategy_id is not None:
        cat, name, status = f"USER:{s.strategy_id}", meta.get("name") or s.strategy, "moja strategija"
    elif s.strategy.startswith("ICT_"):
        cat, name, status = s.strategy, meta.get("name") or s.strategy, "NIJE PROŠLO TEST"
    else:
        cat = "TRADING"
        name, status = SIGNAL_SOURCES["TRADING"]["name"], SIGNAL_SOURCES["TRADING"]["status"]
    reason = meta.get("reason")
    if not reason and meta.get("phases"):
        reason = " → ".join(str(k) for k in meta["phases"])
    t = meta.get("bar_t") or int(s.created_at.timestamp())
    return {
        "id": f"sig:{s.id}",
        "source": cat,
        "source_name": name,
        "status": status,
        "symbol": s.symbol,
        "side": s.direction,
        "state": PHASE_STATE.get(s.phase, s.phase),
        "phase": s.phase,
        "time": int(t),
        "entry": s.entry,
        "sl": s.stop,
        "tp": s.target,
        "rr": s.rr,
        "result": s.result_r,
        "unit": "R",
        "reason": reason or "",
        "tf": meta.get("tf") or "5m",
        "is_demo": s.is_demo,
        "signal_id": s.id,
    }


@router.get("/signals/feed")
def feed(days: int = 7, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Every strategy's recent signals in one list: own model, ICT models, own strategies and the paper bots."""
    from app.services.bots import overview
    from app.services.notifier import SIGNAL_SOURCES, source_enabled

    since = datetime.now(UTC) - timedelta(days=max(1, min(days, 60)))
    rows = db.scalars(
        select(TradeSignal)
        .where(TradeSignal.created_at >= since)
        .where(or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id))
        .order_by(TradeSignal.created_at.desc())
        .limit(600)
    ).all()
    items = [_signal_row(s) for s in rows]
    cut = int(since.timestamp())
    for b in overview()["bots"]:
        cat = b["category"]
        meta = SIGNAL_SOURCES.get(cat, {})
        for i, t in enumerate(b.get("trades", [])):
            if t["state"] == "zatvoren" and (t.get("time") or 0) < cut:
                continue
            items.append(
                {
                    "id": f"bot:{b['key']}:{t['symbol']}:{t.get('time')}:{i}",
                    "source": cat,
                    "source_name": b["name"],
                    "status": meta.get("status", b.get("evidence", "")),
                    "symbol": t["symbol"],
                    "side": t["side"],
                    "state": t["state"],
                    "phase": t["state"],
                    "time": t.get("time"),
                    "entry": t.get("entry"),
                    "sl": t.get("sl"),
                    "tp": t.get("tp"),
                    "exit": t.get("exit"),
                    "rr": None,
                    "result": t.get("result"),
                    "unit": t.get("unit", "R"),
                    "reason": t.get("note", ""),
                    "tf": b["tf"],
                    "is_demo": False,
                    "bot": b["key"],
                }
            )
    items.sort(key=lambda x: x.get("time") or 0, reverse=True)
    enabled = {k: source_enabled(user, k) for k in SIGNAL_SOURCES}
    for x in items:
        x["enabled"] = enabled.get(x["source"], True)
    return {
        "items": items[:800],
        "enabled": enabled,
        "disclaimer": "Informativno, nije financijski savjet. Samo signali; aplikacija ne izvršava naloge.",
    }
