"""Manual positions, allocation, portfolio risk with explanations, DCA reminders."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DcaReminder, Instrument, Position, User
from app.services.market import get_series
from app.services.notifier import notify
from app.services.risk import LEVELS, PERIODS_PER_YEAR, max_drawdown, score_risk


def portfolio_view(db: Session, user: User) -> dict:
    positions = list(db.scalars(select(Position).where(Position.user_id == user.id)))
    rows: list[dict[str, Any]] = []
    series: dict[str, np.ndarray] = {}
    any_demo = False
    for p in positions:
        inst = db.get(Instrument, p.symbol)
        res = get_series(db, p.symbol, "1d", 400)
        price = res.candles[-1].close if res.candles else None
        any_demo |= res.is_demo
        if res.status == "ok":
            series[p.symbol] = np.array([c.close for c in res.candles])
        rows.append(
            {
                "id": p.id,
                "symbol": p.symbol,
                "name": inst.name if inst else p.symbol,
                "asset_class": inst.asset_class if inst else "stock",
                "quantity": p.quantity,
                "avg_price": p.avg_price,
                "price": price,
                "value": price * p.quantity if price else None,
                "pnl_pct": (price / p.avg_price - 1) if price and p.avg_price else None,
                "is_demo": res.is_demo,
                "status": res.status,
                "note": p.note,
            }
        )
    total = sum(r["value"] or 0 for r in rows)
    for r in rows:
        r["weight"] = (r["value"] / total) if total and r["value"] else None
    by_class: dict[str, float] = {}
    for r in rows:
        if r["value"]:
            by_class[r["asset_class"]] = by_class.get(r["asset_class"], 0) + r["value"]
    # portfolio daily value series over the common window (current weights, buy-and-hold proxy)
    port = None
    if series:
        n = min(len(s) for s in series.values())
        if n >= 31:
            port = sum(
                (series[r["symbol"]][-n:] / series[r["symbol"]][-n] * (r["value"] or 0))
                for r in rows
                if r["symbol"] in series and r["value"]
            )
    for r in rows:
        s = series.get(r["symbol"])
        if s is None:
            r["risk"] = None
            continue
        rest = None
        others = [o for o in rows if o["symbol"] != r["symbol"] and o["symbol"] in series and o["value"]]
        if others:
            n = min(len(series[o["symbol"]]) for o in others + [r])
            rest = sum(series[o["symbol"]][-n:] / series[o["symbol"]][-n] * o["value"] for o in others)
        res = get_series(db, r["symbol"], "1d", 400)
        r["risk"] = score_risk(
            s, [c.volume for c in res.candles], r["asset_class"], rest, "ostatkom portfelja"
        ).to_dict()
    total_risk = _total_risk(port, rows, by_class, total)
    return {"positions": rows, "total_value": total, "allocation": by_class, "risk": total_risk, "any_demo": any_demo}


def _total_risk(port, rows, by_class, total) -> dict:
    if port is None or not total:
        return {"level": None, "explanation": ["Nema dovoljno podataka (dodaj pozicije s cijenama)."]}
    lr = np.diff(np.log(port[-31:]))
    vol = float(np.std(lr, ddof=1) * np.sqrt(PERIODS_PER_YEAR["stock"]))
    dd = max_drawdown(port[-252:]) or 0.0
    top_w = max((r["weight"] or 0) for r in rows)
    top_class = max(by_class.items(), key=lambda kv: kv[1])
    pts = (
        (0 if vol < 0.12 else 1 if vol < 0.25 else 2) * 2
        + (0 if dd < 0.15 else 1 if dd < 0.3 else 2) * 2
        + (0 if top_w < 0.25 else 1 if top_w < 0.5 else 2)
    )
    level = LEVELS[0 if pts <= 2 else 1 if pts <= 6 else 2]
    exp = [
        f"Volatilnost portfelja (30 d, godišnje): {vol * 100:.1f} %.",
        f"Najveći pad vrijednosti portfelja u zadnjih 12 mj.: {dd * 100:.1f} %.",
        f"Najveća pojedinačna pozicija čini {top_w * 100:.0f} % portfelja; najveća klasa: {top_class[0]} "
        f"({top_class[1] / total * 100:.0f} %).",
        "Što bi smanjilo rizik: manja najveća pozicija (ispod 25 %), više nekoreliranih klasa imovine, "
        "manji udio volatilnih stavki (kripto).",
    ]
    exp = [e.replace(".", ",", 1) if e[:-1].count(".") else e for e in exp[:2]] + exp[2:]
    return {"level": level, "volatility": vol, "max_drawdown": dd, "top_weight": top_w, "explanation": exp}


def send_dca_reminders(db: Session) -> dict:
    sent = 0
    for rem in db.scalars(select(DcaReminder).where(DcaReminder.active.is_(True))):
        user = db.get(User, rem.user_id)
        if user is None:
            continue
        today = datetime.now(UTC).astimezone(ZoneInfo(user.timezone)).date()
        last = rem.last_sent.astimezone(ZoneInfo(user.timezone)).date() if rem.last_sent else None
        due = today.day >= rem.day_of_month and (last is None or (last.year, last.month) != (today.year, today.month))
        if not due:
            continue
        res = notify(
            db,
            user,
            "DCA",
            f"DCA podsjetnik: {rem.symbol}",
            f"Planirana mjesečna uplata {rem.amount:.2f} u {rem.symbol}. Ništa se ne kupuje automatski.",
            url="/portfelj",
            dedup_key=f"dca:{rem.id}:{today:%Y-%m}",
        )
        if res in ("sent", "suppressed"):
            rem.last_sent = datetime.now(UTC)
            db.commit()
        sent += res == "sent"
    return {"sent": sent}
