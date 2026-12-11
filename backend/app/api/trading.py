from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import audit, current_user
from app.models import TradeSignal, User
from app.services import trading

router = APIRouter(prefix="/api/trading")


@router.get("/overview")
def overview(_: User = Depends(current_user)) -> dict:
    s = get_settings()
    return {
        "strategy": trading.strategy_overview(),
        "symbols": [x.strip() for x in s.trading_symbols.split(",") if x.strip()],
        "disclaimer": "Informativno, nije financijski savjet.",
    }


@router.get("/live/{symbol}")
def live(symbol: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return trading.live_view(db, symbol.upper())


@router.get("/signals")
def signals(limit: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(TradeSignal)
        .where(or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id))
        .order_by(TradeSignal.created_at.desc())
        .limit(min(limit, 200))
    ).all()
    from app.services.journal import decisions_for

    dec = decisions_for(db, user, [r.id for r in rows])
    return {
        "items": [
            {
                "id": r.id,
                "decision": dec.get(r.id),
                "strategy": r.strategy,
                "strategy_id": r.strategy_id,
                "mine": r.user_id is not None,
                "symbol": r.symbol,
                "direction": r.direction,
                "phase": r.phase,
                "entry": r.entry,
                "stop": r.stop,
                "target": r.target,
                "rr": r.rr,
                "result_r": r.result_r,
                "validated": r.validated,
                "is_demo": r.is_demo,
                "source": r.data_source,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/history")
def history(
    offset: int = 0,
    limit: int = 30,
    symbol: str | None = None,
    period: str | None = None,
    _: User = Depends(current_user),
) -> dict:
    items = [dict(t, idx=i) for i, t in enumerate(trading.history())]
    if symbol:
        items = [t for t in items if t["symbol"] == symbol.upper()]
    if period:
        items = [t for t in items if t["period"] == period]
    items.sort(key=lambda t: -t["signal_time"])
    return {"total": len(items), "items": items[offset : offset + min(limit, 100)]}


@router.get("/history/{idx}/chart")
def history_chart(idx: int, _: User = Depends(current_user)) -> dict:
    out = trading.history_chart(idx)
    if out.get("status") != "ok" and "trade" not in out and out.get("message") is None:
        raise HTTPException(404, "Nema tradea")
    return out


@router.get("/trend")
def trend(_: User = Depends(current_user)) -> dict:
    from app.services import trend as trend_service

    return trend_service.view()


@router.get("/crypto-trend")
def crypto_trend(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services import crypto_trend as ct

    v = ct.view(db)
    for c in v["coins"]:
        c.pop("_closed", None)
        if c.get("position"):
            c["position"]["size"] = ct.size(c["position"]["entry"], c["position"]["initial_stop"])
    return v


@router.get("/forward")
def forward(_: User = Depends(current_user)) -> dict:
    from app.services import forward as fw

    return fw.view()


class DecisionIn(BaseModel):
    decision: str = Field(pattern="^(usao|preskocio|propustio)$")
    reason: str | None = Field(default=None, max_length=500)
    tags: list[str] = Field(default_factory=list, max_length=10)
    result_r: float | None = Field(default=None, ge=-20, le=50)


@router.put("/signals/{sid}/decision")
def put_decision(sid: int, body: DecisionIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Journal: took it, skipped it or missed it, and why. A record only; nothing is executed."""
    from app.services import journal

    sig = journal.visible(db, user, sid)
    if sig is None:
        raise HTTPException(404, "nema signala")
    journal.set_decision(db, user, sig, body.decision, body.reason, body.tags, body.result_r)
    return {"ok": True, "decision": journal.decisions_for(db, user, [sid]).get(sid)}


@router.delete("/signals/{sid}/decision")
def delete_decision(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.models import SignalDecision

    row = db.scalars(
        select(SignalDecision).where(SignalDecision.user_id == user.id, SignalDecision.signal_id == sid)
    ).first()
    if row is not None:
        db.delete(row)
        db.commit()
    return {"ok": True}


@router.get("/discipline")
def get_discipline(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services import journal

    return journal.discipline(db, user)


@router.get("/weekly")
def get_weekly(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """The same summary the Sunday push sends."""
    from app.services import weekly

    s = weekly.summary(db, user)
    title, body = weekly.text(s)
    return {**s, "title": title, "body": body}


@router.get("/calendar/next")
def calendar_next(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services.news import upcoming

    return {"items": upcoming(db, user, limit=5)}


class PropIn(BaseModel):
    enabled: bool | None = None
    daily_loss_pct: float | None = None
    max_loss_pct: float | None = None
    max_trades_day: int | None = None
    max_losses_row: int | None = None
    news_min: int | None = None
    risk_pct: float | None = None
    start: str | None = None


@router.get("/prop")
def get_prop(symbol: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Prop-firm protection: limits and where the user stands (filters signals; never places orders)."""
    from app.services import prop

    return prop.status(db, user, symbol.upper() if symbol else None)


@router.put("/prop")
def put_prop(body: PropIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services import prop

    data = body.model_dump(exclude_unset=True)
    try:
        upd = prop.clean(data)
    except ValueError as exc:
        raise HTTPException(422, "neispravan datum početka (YYYY-MM-DD)") from exc
    user.prop_rules = {**(user.prop_rules or {}), **upd}
    db.commit()
    return prop.status(db, user)


class SourcesIn(BaseModel):
    sources: dict[str, bool]


@router.get("/signal-sources")
def get_sources(user: User = Depends(current_user)) -> dict:
    """Which shared strategies send this user signal pushes (own strategies are switched in Moje strategije)."""
    from app.services.notifier import SIGNAL_SOURCES, source_enabled

    return {"items": [{"key": k, **v, "enabled": source_enabled(user, k)} for k, v in SIGNAL_SOURCES.items()]}


@router.put("/signal-sources")
def put_sources(body: SourcesIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services.notifier import SIGNAL_SOURCES

    bad = [k for k in body.sources if k not in SIGNAL_SOURCES]
    if bad:
        raise HTTPException(422, f"Nepoznata strategija: {', '.join(bad)}")
    user.signal_sources = {**(user.signal_sources or {}), **body.sources}
    db.commit()
    audit(db, user, "izvori_signala", body.sources)
    return get_sources(user)
