"""Weekly report: one push on Sunday evening with the week in numbers and the next step. Only a notification."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import TradeSignal, User, UserStrategy


def summary(db: Session, user: User, now: datetime | None = None) -> dict:
    from app.services import journal
    from app.services.news import upcoming
    from app.services.user_signals import UNLOCK, forward

    now = now or datetime.now(UTC)
    since = now - timedelta(days=7)
    sigs = db.scalars(
        select(TradeSignal).where(
            or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id), TradeSignal.created_at >= since
        )
    ).all()
    closed = [s for s in sigs if s.result_r is not None]
    strats = db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id).order_by(UserStrategy.id)).all()
    cur = next((s for s in strats if s.status == "active"), strats[-1] if strats else None)
    fw = forward(db, cur) if cur is not None else None
    need = int(UNLOCK["n"])
    if cur is None:
        step = "Napravi prvu strategiju: tradeovi na suho u replayu, pa Generiraj."
    elif cur.status != "active":
        step = f"Uključi signale za „{cur.name}” kad backtest prođe, da krene forward test."
    elif fw and fw["criteria_met"]:
        step = "Forward test prolazi kriterije. Faza 4 i dalje traži tvoje izričito odobrenje."
    else:
        step = f"Forward test „{cur.name}”: još {max(0, need - (fw or {}).get('closed', 0))} zatvorenih signala."
    disc = journal.discipline(db, user, since=since)
    return {
        "from": since.date().isoformat(),
        "to": now.date().isoformat(),
        "signals": len(sigs),
        "mine": sum(1 for s in sigs if s.user_id is not None),
        "closed": len(closed),
        "sum_r": round(sum(float(s.result_r or 0) for s in closed), 2),
        "wins": sum(1 for s in closed if (s.result_r or 0) > 0),
        "strategy": {"name": cur.name, "status": cur.status, "closed": (fw or {}).get("closed", 0), "need": need}
        if cur
        else None,
        "discipline": {"decided": disc["decided"], "undecided": disc["undecided"], "follow_rate": disc["follow_rate"]},
        "next_events": [e["title"] for e in upcoming(db, user, limit=3, hours=24 * 7)],
        "next_step": step,
    }


def text(s: dict) -> tuple[str, str]:
    title = (
        f"Tjedni izvještaj: {s['signals']} signala, {s['closed']} zatvoreno, Σ {s['sum_r']:+.2f} R"
        if s["signals"]
        else "Tjedni izvještaj: ovaj tjedan nije bilo signala"
    )
    parts = []
    if s["strategy"]:
        parts.append(f"Strategija {s['strategy']['name']}: forward {s['strategy']['closed']}/{s['strategy']['need']}.")
    if s["discipline"]["undecided"]:
        parts.append(f"Nezabilježenih odluka: {s['discipline']['undecided']}.")
    if s["next_events"]:
        parts.append("Važno idući tjedan: " + "; ".join(s["next_events"][:2]) + ".")
    parts.append("Sljedeće: " + s["next_step"])
    return title, " ".join(parts)


def job(db: Session) -> dict:
    from app.services.notifier import notify

    now = datetime.now(UTC)
    week = now.strftime("%G-W%V")
    sent = 0
    for u in db.scalars(select(User).where(User.active.is_(True))):
        title, body = text(summary(db, u, now))
        res = notify(db, u, "TJEDNI", title, body + " Informativno.", url="/", dedup_key=f"weekly:{week}")
        sent += res == "sent"
    return {"sent": sent, "week": week}
