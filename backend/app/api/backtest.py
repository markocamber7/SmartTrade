"""Backtesting API: strategy backtests, manual trades, analysis of manual trades, active strategy."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import state
from app.core.db import get_db
from app.core.security import current_user
from app.models import ManualTrade, User, UserStrategy
from app.services import backtest_lab as BL
from app.services import blind as BLD
from app.services import strategy_builder as SB

router = APIRouter(prefix="/api/backtest")


@router.get("/families")
def families(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    act = db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id, UserStrategy.status == "active")).all()
    return {
        "families": {k: {"name": v["name"], "params": v["params"]} for k, v in BL.FAMILIES.items()},
        "symbols": list(BL.SYMBOLS),
        "years": list(BL.YEARS),
        "active": {"name": act[0].name, "family": act[0].family, "params": act[0].params} if act else None,
        "active_count": len(act),
    }


class RunIn(BaseModel):
    family: str
    params: dict = Field(default_factory=dict)
    years: list[int] = Field(default_factory=lambda: [2022, 2023, 2024])


@router.post("/run")
def run(body: RunIn, _: User = Depends(current_user)) -> dict:
    if body.family not in BL.FAMILIES:
        raise HTTPException(400, "Nepoznata strategija")
    years = tuple(sorted(set(body.years) & set(BL.YEARS)))
    if not years:
        raise HTTPException(400, "Odaberi barem jednu godinu 2022–2025")
    try:
        BL.to_config(body.family, body.params)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"job": BL.start("backtest", BL.job_backtest, body.family, body.params, years)}


@router.get("/jobs/{job}")
def job(job: str, _: User = Depends(current_user)) -> dict:
    return BL.job_status(job)


class TradeIn(BaseModel):
    symbol: str = Field(max_length=32)
    timeframe: str = Field(max_length=8)
    direction: str = Field(pattern="^(long|short)$")
    time: int
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: float | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=500)
    tags: list[str] = Field(default_factory=list, max_length=20)
    exit_time: int | None = None
    exit_price: float | None = Field(default=None, gt=0)
    exit_reason: str | None = Field(default=None, max_length=20)


def _trade(t: ManualTrade) -> dict:
    return {
        "id": t.id,
        "symbol": t.symbol,
        "timeframe": t.timeframe,
        "direction": t.direction,
        "time": t.time,
        "entry": t.entry,
        "stop": t.stop,
        "target": t.target,
        "note": t.note,
        "outcome": t.outcome,
        "tags": t.tags or [],
        "exit_time": t.exit_time,
        "exit_price": t.exit_price,
        "created_at": t.created_at.isoformat(),
    }


@router.get("/manual")
def manual(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ManualTrade).where(ManualTrade.user_id == user.id).order_by(ManualTrade.time)).all()
    items = [_trade(t) for t in rows]
    rs = [t["outcome"].get("r") for t in items if t["outcome"].get("r") is not None]
    return {
        "items": items,
        "n": len(items),
        "sum_r": round(sum(rs), 2) if rs else 0.0,
        "win": (sum(1 for r in rs if r > 0) / len(rs)) if rs else None,
    }


@router.post("/manual")
def add_manual(body: TradeIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    d = 1 if body.direction == "long" else -1
    if (body.entry - body.stop) * d <= 0:
        raise HTTPException(400, "Stop mora biti na strani gubitka")
    if body.target is not None and (body.target - body.entry) * d <= 0:
        raise HTTPException(400, "Cilj mora biti na strani dobiti")
    if body.exit_price is not None:  # dry-run replay: the user's own exit
        r = round((body.exit_price - body.entry) * d / abs(body.entry - body.stop), 2)
        oc = {"status": body.exit_reason or "ručno", "r": r, "exit_time": body.exit_time}
    else:
        oc = SB.outcome(db, body.symbol.upper(), body.time, d, body.entry, body.stop, body.target)
    if BLD.is_blind(user.id, body.symbol, body.time, body.tags):
        oc = {**oc, "blind": True}
    data = body.model_dump(exclude={"exit_reason"})
    t = ManualTrade(user_id=user.id, **{**data, "symbol": body.symbol.upper()}, outcome=oc)
    db.add(t)
    db.commit()
    return _trade(t)


@router.post("/blind")
def blind_start(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Round 34: a random market and day chosen by the server; the date stays hidden in the replay."""
    return BLD.start(db, user.id)


@router.get("/blind")
def blind_stats(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ManualTrade).where(ManualTrade.user_id == user.id).order_by(ManualTrade.time)).all()
    return BLD.stats(list(rows))


@router.delete("/manual/{tid}")
def del_manual(tid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    t = db.get(ManualTrade, tid)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Nema tradea")
    db.delete(t)
    db.commit()
    return {"ok": True}


class AnalyseIn(BaseModel):
    family: str = "auto"


@router.post("/analyse")
def analyse(body: AnalyseIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if body.family != "auto" and body.family not in BL.FAMILIES:
        raise HTTPException(400, "Nepoznata strategija")
    rows = db.scalars(select(ManualTrade).where(ManualTrade.user_id == user.id).order_by(ManualTrade.time)).all()
    if len(rows) < 5:
        raise HTTPException(400, "Odradi barem 5 tradeova na suho (preporuka: 10)")
    trades = [_trade(t) for t in rows]

    def fn(job: str, fam: str, tr: list[dict]) -> dict:
        res = BL.clean(SB.analyse(job, fam, tr))
        state.put(f"bt_analysis:{user.id}", res)
        return res

    return {"job": BL.start("analyse", fn, body.family, trades)}


@router.get("/analysis")
def last_analysis(user: User = Depends(current_user)) -> dict:
    return state.get(f"bt_analysis:{user.id}") or {"status": "none"}


@router.get("/export")
def export(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ManualTrade).where(ManualTrade.user_id == user.id).order_by(ManualTrade.time)).all()
    return BL.export_for_claude([_trade(t) for t in rows], state.get(f"bt_analysis:{user.id}"))


class ActivateIn(BaseModel):
    family: str
    params: dict
    stats: dict | None = None
    symbols: list[str] = Field(default_factory=lambda: ["EURUSD", "GBPUSD"])


@router.post("/activate")
def activate(body: ActivateIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Saves the settings as the user's own strategy (Moje strategije) and turns its signals on (only for this user).
    The 70/30 backtest runs in the background. Signals only, NEPOTVRĐENO."""
    from app.api.strategies import PatchIn, StrategyIn, _create, patch

    st = _create(
        db,
        user,
        StrategyIn(
            name=f"Moja strategija: {BL.FAMILIES.get(body.family, {}).get('name', body.family)}"[:120],
            family=body.family,
            params=body.params,
            symbols=body.symbols,
            source="replay",
        ),
    )
    return patch(st.id, PatchIn(status="active"), user, db)


@router.delete("/activate")
def deactivate(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Pauses all of this user's active strategies (other users are not affected)."""
    for st in db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id, UserStrategy.status == "active")):
        st.status = "paused"
    db.commit()
    return {"ok": True}
