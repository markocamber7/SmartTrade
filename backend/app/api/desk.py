"""Desktop control-room API (status bar, ticker, overview, lab, curves, signal desk, instrument analysis, chart)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import ChartDrawing, SetupReview, TradeSignal, User
from app.services import analysis as A
from app.services import desk as D

router = APIRouter(prefix="/api/desk")


@router.get("/status")
def status(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return D.status(db, user)


@router.get("/ticker")
def ticker(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {"items": D.ticker(db)}


@router.get("/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return D.overview(db, user)


@router.get("/lab")
def lab(_: User = Depends(current_user)) -> dict:
    return D.lab_view()


@router.get("/curves")
def curves(_: User = Depends(current_user)) -> dict:
    return D.curves()


@router.get("/signals")
def signals(symbol: str = "EURUSD", user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    try:
        return D.desk(db, user, symbol.upper())
    except KeyError as exc:
        raise HTTPException(404, "Nepoznat instrument") from exc


@router.get("/analysis/{symbol}")
def analysis(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    try:
        return A.analyse(db, user, symbol.upper())
    except KeyError as exc:
        raise HTTPException(404, "Nepoznat instrument") from exc


@router.get("/chart/{symbol}")
def chart(
    symbol: str,
    tf: str = "M15",
    source: str = "live",
    around: int | None = None,
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    if source not in ("live", "histdata"):
        raise HTTPException(400, "source: live | histdata")
    try:
        return D.chart(db, symbol.upper(), tf.upper(), source, around)
    except KeyError as exc:
        raise HTTPException(404, "Nepoznat instrument") from exc
    except ValueError as exc:
        raise HTTPException(400, "Nepoznat timeframe") from exc


class DrawingsIn(BaseModel):
    data: list = Field(default_factory=list, max_length=500)


@router.get("/drawings/{symbol}")
def get_drawings(symbol: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    row = db.scalars(
        select(ChartDrawing).where(ChartDrawing.user_id == user.id, ChartDrawing.symbol == symbol.upper())
    ).first()
    return {"symbol": symbol.upper(), "data": row.data if row else []}


@router.put("/drawings/{symbol}")
def put_drawings(
    symbol: str, body: DrawingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    row = db.scalars(
        select(ChartDrawing).where(ChartDrawing.user_id == user.id, ChartDrawing.symbol == symbol.upper())
    ).first()
    from app.services.drawing_alerts import merge

    if row is None:
        row = ChartDrawing(user_id=user.id, symbol=symbol.upper(), data=merge([], body.data))
        db.add(row)
    else:
        row.data = merge(list(row.data or []), body.data)
        row.updated_at = datetime.now(UTC)
    db.commit()
    return {"symbol": symbol.upper(), "data": row.data}


class ReviewIn(BaseModel):
    symbol: str = Field(max_length=32)
    timeframe: str = Field(max_length=8)
    element: str = Field(max_length=32)
    element_time: int | None = None
    verdict: str = Field(pattern="^(klopi|ne_klopi)$")
    note: str | None = Field(default=None, max_length=500)


@router.post("/reviews")
def add_review(body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    r = SetupReview(user_id=user.id, **{**body.model_dump(), "symbol": body.symbol.upper()})
    db.add(r)
    db.commit()
    return {"id": r.id}


@router.get("/reviews")
def reviews(symbol: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    q = select(SetupReview).where(SetupReview.user_id == user.id).order_by(SetupReview.created_at.desc()).limit(200)
    if symbol:
        q = q.where(SetupReview.symbol == symbol.upper())
    rows = db.scalars(q).all()
    agree = sum(1 for r in rows if r.verdict == "klopi")
    return {
        "items": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "timeframe": r.timeframe,
                "element": r.element,
                "element_time": r.element_time,
                "verdict": r.verdict,
                "note": r.note,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "agreement": (agree / len(rows)) if rows else None,
    }


class AccountIn(BaseModel):
    account_size: float = Field(gt=0, le=1e9)
    account_currency: str = Field(pattern="^(EUR|USD)$")


@router.put("/account")
def account(body: AccountIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    user.account_size = body.account_size
    user.account_currency = body.account_currency
    db.commit()
    return {"account_size": user.account_size, "account_currency": user.account_currency}


@router.get("/journal")
def journal(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services import forward as FW

    rows = db.scalars(
        select(TradeSignal)
        .where(or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id))
        .order_by(TradeSignal.created_at.desc())
        .limit(100)
    ).all()
    closed = [r.result_r for r in rows if r.result_r is not None]
    fw = FW.view()
    return {
        "guard": A.risk_today(db),
        "account": user.account_size,
        "account_currency": user.account_currency,
        "signals": [
            {
                "id": r.id,
                "symbol": r.symbol,
                "direction": r.direction,
                "phase": r.phase,
                "entry": r.entry,
                "stop": r.stop,
                "target": r.target,
                "rr": r.rr,
                "result_r": r.result_r,
                "is_demo": r.is_demo,
                "validated": r.validated,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "closed_n": len(closed),
        "closed_sum_r": sum(closed) if closed else 0.0,
        "paper": {"meta": fw.get("meta", {}), "summary": fw.get("summary", {}), "trades": fw.get("trades", [])[-100:]},
        "limits": {"per_trade": 0.01, "reduced": 0.005, "daily": 0.02, "weekly": 0.05, "pause_after_losses": 3},
    }


# ------------------------------------------------------------------ trades the user actually took
class TakenIn(BaseModel):
    symbol: str = Field(max_length=32)
    direction: str = Field(pattern="^(long|short)$")
    opened_at: datetime | None = None
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: float | None = Field(default=None, gt=0)
    size: float | None = Field(default=None, gt=0)
    risk_pct: float = Field(default=1.0, gt=0, le=10)
    note: str | None = Field(default=None, max_length=500)


class CloseIn(BaseModel):
    exit_price: float = Field(gt=0)
    closed_at: datetime | None = None


def _taken(t) -> dict:
    return {
        "id": t.id,
        "symbol": t.symbol,
        "direction": t.direction,
        "opened_at": t.opened_at.isoformat(),
        "entry": t.entry,
        "stop": t.stop,
        "target": t.target,
        "size": t.size,
        "risk_pct": t.risk_pct,
        "closed_at": t.closed_at.isoformat() if t.closed_at else None,
        "exit_price": t.exit_price,
        "r": t.r,
        "pnl_pct": round(t.r * t.risk_pct, 2) if t.r is not None else None,
        "note": t.note,
        "status": "zatvoren" if t.closed_at else "otvoren",
    }


def r_multiple(direction: str, entry: float, stop: float, exit_price: float) -> float:
    d = 1 if direction == "long" else -1
    return round((exit_price - entry) * d / abs(entry - stop), 2)


@router.get("/trades")
def trades(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.models import ExecutedTrade

    rows = db.scalars(
        select(ExecutedTrade).where(ExecutedTrade.user_id == user.id).order_by(ExecutedTrade.opened_at.desc())
    ).all()
    items = [_taken(t) for t in rows]
    closed = [t for t in items if t["r"] is not None]
    rs = [t["r"] for t in closed]
    return {
        "items": items,
        "stats": {
            "n": len(items),
            "closed": len(closed),
            "open": len(items) - len(closed),
            "win": (sum(1 for r in rs if r > 0) / len(rs)) if rs else None,
            "sum_r": round(sum(rs), 2) if rs else 0.0,
            "avg_r": round(sum(rs) / len(rs), 2) if rs else None,
            "pnl_pct": round(sum(t["pnl_pct"] for t in closed), 2) if closed else 0.0,
        },
        "guard": A.risk_today(db),
    }


@router.post("/trades")
def add_trade(body: TakenIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.models import ExecutedTrade

    d = 1 if body.direction == "long" else -1
    if (body.entry - body.stop) * d <= 0:
        raise HTTPException(400, "Stop mora biti na strani gubitka (ispod ulaza za kupnju, iznad za prodaju)")
    t = ExecutedTrade(
        user_id=user.id,
        **{**body.model_dump(), "symbol": body.symbol.upper(), "opened_at": body.opened_at or datetime.now(UTC)},
    )
    db.add(t)
    db.commit()
    return _taken(t)


@router.put("/trades/{tid}/close")
def close_trade(tid: int, body: CloseIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.models import ExecutedTrade

    t = db.get(ExecutedTrade, tid)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Nema tradea")
    t.exit_price = body.exit_price
    t.closed_at = body.closed_at or datetime.now(UTC)
    t.r = r_multiple(t.direction, t.entry, t.stop, body.exit_price)
    db.commit()
    return _taken(t)


@router.delete("/trades/{tid}")
def delete_trade(tid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.models import ExecutedTrade

    t = db.get(ExecutedTrade, tid)
    if t is None or t.user_id != user.id:
        raise HTTPException(404, "Nema tradea")
    db.delete(t)
    db.commit()
    return {"ok": True}


@router.get("/macro")
def macro(_: User = Depends(current_user)) -> dict:
    return D.macro_view()


@router.get("/data-quality")
def data_quality(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return D.data_quality(db)


def _rsi2_index() -> dict:
    from app.services import rsi2_index

    return rsi2_index.view()


def _paper217() -> dict:
    from app.services import paper217

    return paper217.view()


def _orb5() -> dict:
    from app.services import orb5_paper

    return orb5_paper.view()


def _dvol() -> dict:
    from app.services import dvol_stretch

    return dvol_stretch.view()


def _supertrend_1h() -> dict:
    from app.services import supertrend_1h

    return supertrend_1h.view()


def _index_vrp() -> dict:
    from app.services import index_vrp

    return index_vrp.view()


def _night_hunt() -> dict:
    from app.services import night_hunt

    return night_hunt.view()


def _tsmom_weekly() -> dict:
    from app.services import tsmom_weekly

    return tsmom_weekly.view()


def _portfolio_bot() -> dict:
    from app.services import portfolio_bot

    return portfolio_bot.view()


def _trend_h4() -> dict:
    from app.services import trend_h4

    return trend_h4.view()


@router.get("/accuracy")
def accuracy(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """How the app's own calls are doing: Puls tržišta, Prilike, strategy signals and the forward test."""
    from app.services import forward as FW
    from app.services import news_desk as N

    sig = db.scalars(
        select(TradeSignal).where(
            TradeSignal.result_r.is_not(None), TradeSignal.is_demo.is_(False), TradeSignal.user_id.is_(None)
        )
    ).all()
    rs = [float(x.result_r) for x in sig if x.result_r is not None]
    fw = FW.view()
    from app.core.config import get_settings
    from app.models import UserStrategy
    from app.services import user_signals as US
    from app.services.market import get_series

    mine = []
    for st in db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id).order_by(UserStrategy.id)):
        f = US.forward(db, st)
        oos = (st.backtest or {}).get("out_of_sample") or {}
        mine.append(
            {
                "id": st.id,
                "name": st.name,
                "status": st.status,
                "closed": f["closed"],
                "mean_r": f["mean_r"],
                "win": f["win"],
                "p": f["p"],
                "criteria_met": f["criteria_met"],
                "expected_mean_r": oos.get("mean_r"),
            }
        )
    bench = get_series(db, "SPY", "1d", 5)
    why = []
    if not get_settings().twelvedata_api_key:
        why.append(
            "Nema TWELVEDATA_API_KEY: dionice i ETF-ovi su DEMO, pa se njihove preporuke ne broje "
            "(besplatan ključ, vidi docs/KLJUCEVI.md)."
        )
    if bench.is_demo or not bench.candles:
        why.append("S&P 500 (SPY) nema stvarnu cijenu: usporedba s indeksom se ne računa, mjeri se samo smjer.")
    why.append("Ishodi se mjere nakon 1, 5 i 20 dana, pa prvi rezultati dolaze tek nakon prvog dana praćenja.")
    col = N.collection(db)
    if col["real"] and not col["by_rec"].get("KUPI") and not col["by_rec"].get("PRODAJ"):
        why.append(
            "Sve dosadašnje preporuke su DRŽI ili NEMA (premalo izvora: kalendar, FRED, vijesti). Zato tablica KUPI / "
            "PRODAJ čeka, a mjeri se „smjer ocjene“ ispod."
        )
    if not col["total"]:
        why.append("Radnik još nije zabilježio nijednu preporuku (pokreće se svaki sat; provjeri Zdravlje sustava).")
    return {
        "mine": mine,
        "why_empty": why,
        "bench_real": not bench.is_demo and bool(bench.candles),
        "puls": N.evaluate(db),
        "lean": N.evaluate_lean(db),
        "collection": col,
        "prilike": N.evaluate(db, ("PRILIKA",)),
        "signals": {
            "n": len(rs),
            "win": (sum(1 for r in rs if r > 0) / len(rs)) if rs else None,
            "avg_r": (sum(rs) / len(rs)) if rs else None,
        },
        "forward": {"meta": fw.get("meta", {}), "summary": fw.get("summary", {})},
        "trend_h4": _trend_h4(),
        "rsi2_index": _rsi2_index(),
        "orb5": _orb5(),
        "paper217": _paper217(),
        "portfolio_bot": _portfolio_bot(),
        "dvol_stretch": _dvol(),
        "supertrend_1h": _supertrend_1h(),
        "tsmom_weekly": _tsmom_weekly(),
        "index_vrp": _index_vrp(),
        "night_hunt": _night_hunt(),
        "note": "Mjeri se samo na stvarnim (ne DEMO) cijenama. Prije ~30 ishoda rezultat je slučajnost, ne dokaz.",
    }
