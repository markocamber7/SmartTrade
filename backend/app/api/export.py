"""Each user exports their own data (CSV) and the generated thesis chapter (Markdown)."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import ManualTrade, TradeSignal, User, UserStrategy
from app.services.report import results_markdown

router = APIRouter(prefix="/api/export", tags=["export"])


def _csv(name: str, header: list[str], rows: list[list]) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(header)
    w.writerows(rows)
    return Response(
        "﻿" + buf.getvalue(),  # BOM: Excel opens Croatian letters correctly
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _iso(t: int | None) -> str:
    return datetime.fromtimestamp(t, UTC).isoformat() if t else ""


@router.get("/trades.csv")
def trades(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    rows = db.scalars(select(ManualTrade).where(ManualTrade.user_id == user.id).order_by(ManualTrade.time)).all()
    return _csv(
        "moji_tradeovi.csv",
        [
            "id",
            "vrijeme_utc",
            "simbol",
            "tf",
            "smjer",
            "ulaz",
            "stop",
            "cilj",
            "izlaz_utc",
            "izlaz_cijena",
            "ishod",
            "r",
            "oznake",
            "biljeska",
        ],
        [
            [
                t.id,
                _iso(t.time),
                t.symbol,
                t.timeframe,
                t.direction,
                t.entry,
                t.stop,
                t.target,
                _iso(t.exit_time),
                t.exit_price,
                (t.outcome or {}).get("status"),
                (t.outcome or {}).get("r"),
                "|".join(t.tags or []),
                t.note or "",
            ]
            for t in rows
        ],
    )


@router.get("/signals.csv")
def signals(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    names = {s.id: s.name for s in db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id))}
    rows = db.scalars(select(TradeSignal).where(TradeSignal.user_id == user.id).order_by(TradeSignal.created_at)).all()
    return _csv(
        "moji_signali.csv",
        [
            "id",
            "strategija",
            "svijeca_utc",
            "zabiljezeno_utc",
            "simbol",
            "smjer",
            "faza",
            "ulaz",
            "stop",
            "cilj",
            "rr",
            "r",
            "kontrola_suprotni_r",
            "kasnjenje_s",
            "slippage_r",
        ],
        [
            [
                s.id,
                names.get(s.strategy_id or 0, s.strategy),
                _iso((s.meta or {}).get("bar_t")),
                s.created_at.isoformat() if s.created_at else "",
                s.symbol,
                s.direction,
                s.phase,
                s.entry,
                s.stop,
                s.target,
                s.rr,
                s.result_r,
                ((s.meta or {}).get("control") or {}).get("r"),
                (s.meta or {}).get("lag_s"),
                (s.meta or {}).get("slip_r"),
            ]
            for s in rows
        ],
    )


@router.get("/rezultati.md")
def results(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    return Response(
        results_markdown(db, user),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="rezultati.md"'},
    )
