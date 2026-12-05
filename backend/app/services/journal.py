"""Journal linked to signals: did you take the signal, skip it or miss it, and why.

Discipline compares three numbers on closed signals: what the signals made (if you had taken all of them), what the
ones you took made, and what the ones you skipped made. It is a record for learning, not advice, and places no orders.
"""

from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import SignalDecision, TradeSignal, User

DECISIONS = {"usao": "ušao", "preskocio": "preskočio", "propustio": "propustio"}
MIN_N = 10


def visible(db: Session, user: User, signal_id: int) -> TradeSignal | None:
    s = db.get(TradeSignal, signal_id)
    if s is None or (s.user_id is not None and s.user_id != user.id):
        return None
    return s


def set_decision(
    db: Session,
    user: User,
    sig: TradeSignal,
    decision: str,
    reason: str | None,
    tags: list[str],
    result_r: float | None,
) -> SignalDecision:
    if decision not in DECISIONS:
        raise ValueError(decision)
    row = db.scalars(
        select(SignalDecision).where(SignalDecision.user_id == user.id, SignalDecision.signal_id == sig.id)
    ).first()
    now = datetime.now(UTC)
    if row is None:
        row = SignalDecision(user_id=user.id, signal_id=sig.id, created_at=now)
        db.add(row)
    row.decision = decision
    row.reason = (reason or "").strip()[:500] or None
    row.tags = [t.strip()[:40] for t in tags if t.strip()][:10]
    row.result_r = result_r
    row.updated_at = now
    db.commit()
    return row


def decisions_for(db: Session, user: User, ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    rows = db.scalars(
        select(SignalDecision).where(SignalDecision.user_id == user.id, SignalDecision.signal_id.in_(ids))
    ).all()
    return {
        r.signal_id: {"decision": r.decision, "reason": r.reason, "tags": r.tags or [], "result_r": r.result_r}
        for r in rows
    }


def _mean(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 3) if xs else None


def discipline(db: Session, user: User, since: datetime | None = None) -> dict:
    q = select(TradeSignal).where(or_(TradeSignal.user_id.is_(None), TradeSignal.user_id == user.id))
    if since is not None:
        q = q.where(TradeSignal.created_at >= since)
    sigs = db.scalars(q).all()
    dec = decisions_for(db, user, [s.id for s in sigs])
    counts = Counter(d["decision"] for d in dec.values())
    closed = [s for s in sigs if s.result_r is not None]
    taken = [
        (dec[s.id]["result_r"] if dec[s.id]["result_r"] is not None else float(s.result_r or 0.0))
        for s in closed
        if s.id in dec and dec[s.id]["decision"] == "usao"
    ]
    skipped = [float(s.result_r or 0.0) for s in closed if s.id in dec and dec[s.id]["decision"] != "usao"]
    all_r = [float(s.result_r or 0.0) for s in closed]
    decided = sum(counts.values())
    reasons = Counter(t for d in dec.values() if d["decision"] != "usao" for t in d["tags"]).most_common(5)
    n_dec_closed = len(taken) + len(skipped)
    if n_dec_closed < MIN_N:
        verdict = (
            f"Premalo zabilježenih zatvorenih signala za zaključak ({n_dec_closed}/{MIN_N}). Bilježi svaku odluku."
        )
    elif _mean(taken) is not None and _mean(all_r) is not None and (_mean(taken) or 0) < (_mean(all_r) or 0):
        verdict = "Tvoji tradeovi su lošiji od signala: preskačeš ili ručno mijenjaš dobre signale. Pogledaj razloge."
    else:
        verdict = "Tvoji tradeovi nisu lošiji od signala. Disciplina ne smanjuje rezultat."
    return {
        "signals": len(sigs),
        "decided": decided,
        "undecided": len(sigs) - decided,
        "counts": {k: counts.get(k, 0) for k in DECISIONS},
        "follow_rate": round(counts.get("usao", 0) / decided, 3) if decided else None,
        "closed": len(closed),
        "mean_r_all": _mean(all_r),
        "mean_r_taken": _mean(taken),
        "mean_r_skipped": _mean(skipped),
        "sum_r_taken": round(sum(taken), 3),
        "sum_r_all": round(sum(all_r), 3),
        "n_taken": len(taken),
        "n_skipped": len(skipped),
        "top_reasons": [{"tag": t, "n": n} for t, n in reasons],
        "verdict": verdict,
        "note": "Rezultat signala računa aplikacija; tvoj rezultat je tvoj upis (ili rezultat signala ako ga nisi "
        "upisao). Informativno, nije financijski savjet.",
    }
