"""Trader tools: price alerts, the five-question tutor before a trade, and the bull / bear / risk debate.

Nothing here places orders. Alerts only push a notification; the tutor only records answers; the debate only
restates facts that came from stored sources (Claude may phrase them when a key is set, never add new facts).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Instrument, PriceAlert, TradeChecklist, User
from app.services.market import get_series

QUESTIONS = [
    ("why", "Zašto misliš da će cijena ići u tom smjeru? (koja zona, koji narativ)"),
    ("stop", "Gdje je stop i zašto baš tamo? (iza sweepa / CISD-a)"),
    ("target", "Koji je cilj (prva likvidnost) i koliki je omjer rizik : dobit?"),
    ("invalid", "Što bi poništilo ideju prije ulaza?"),
    ("context", "Slaže li se s višim TF-om, fundamentima i nadolazećim vijestima?"),
]
MIN_ANSWER = 10


# ------------------------------------------------------------------ alerts
def last_price(db: Session, symbol: str) -> float | None:
    for tf in ("5m", "1d"):
        res = get_series(db, symbol, tf, 3)
        if res.status == "ok" and res.candles:
            return res.candles[-1].close
    return None


def crossed(condition: str, level: float, price: float) -> bool:
    return price >= level if condition == "above" else price <= level


def check_alerts(db: Session) -> dict:
    from app.services.notifier import notify

    fired = 0
    rows = db.scalars(select(PriceAlert).where(PriceAlert.active.is_(True))).all()
    prices: dict[str, float | None] = {}
    for a in rows:
        if a.symbol not in prices:
            prices[a.symbol] = last_price(db, a.symbol)
        p = prices[a.symbol]
        if p is None or not crossed(a.condition, a.price, p):
            continue
        a.active = False
        a.triggered_at = datetime.now(UTC)
        a.triggered_price = p
        db.commit()
        user = db.get(User, a.user_id)
        if user is not None:
            word = "iznad" if a.condition == "above" else "ispod"
            notify(
                db,
                user,
                "price_alert",
                f"{a.symbol} {word} {a.price:g}",
                f"Cijena {p:g}. {a.note or ''}".strip(),
                url=f"/trzista/{a.symbol}",
                dedup_key=f"alert:{a.id}",
            )
        fired += 1
    return {"checked": len(rows), "fired": fired}


def run_alerts(db: Session) -> dict:
    """Every 5 minutes: price alerts, alerts drawn on the chart, 15-minute calendar reminders."""
    from app.services import drawing_alerts
    from app.services.news import calendar_reminders

    return {**check_alerts(db), "drawings": drawing_alerts.check(db), "calendar_15": calendar_reminders(db)}


# ------------------------------------------------------------------ tutor
def evaluate_checklist(answers: dict[str, str], analysis: dict | None) -> dict:
    """Deterministic checks: every question answered, R:R ≥ 2, daily risk guard, higher TF, fundamentals, news."""
    missing = [k for k, _ in QUESTIONS if len((answers.get(k) or "").strip()) < MIN_ANSWER]
    checks: dict[str, dict] = {
        "answers": {
            "ok": not missing,
            "text": "sva pitanja odgovorena" if not missing else f"nedostaje: {', '.join(missing)}",
        }
    }
    if analysis:
        pos = (analysis.get("risk") or {}).get("position") or {}
        rr = pos.get("rr")
        checks["rr"] = {"ok": rr is not None and rr >= 2, "text": f"R:R 1:{rr}" if rr else "nema cilja ≥ 1R"}
        g = (analysis.get("risk") or {}).get("guard") or {}
        checks["guard"] = {"ok": bool(g.get("allowed")), "text": g.get("reason", "nema podataka")}
        setup = (analysis.get("risk") or {}).get("setup") or {}
        htf = analysis.get("htf_dir") or 0
        checks["htf"] = {
            "ok": not htf or setup.get("dir") == htf,
            "text": "u smjeru višeg TF-a" if not htf or setup.get("dir") == htf else "protiv višeg TF-a",
        }
        checks["fund"] = {
            "ok": not analysis.get("against_fundamentals"),
            "text": "fundamenti nisu protiv" if not analysis.get("against_fundamentals") else "PROTIV FUNDAMENTALA",
        }
        ev = analysis.get("event")
        checks["news"] = {
            "ok": ev is None,
            "text": f"vijest visokog utjecaja: {ev['title']}" if ev else "nema vijesti visokog utjecaja u 24 h",
        }
    ready = all(c["ok"] for c in checks.values())
    return {"checks": checks, "ready": ready}


def save_checklist(
    db: Session, user: User, symbol: str, answers: dict[str, str], analysis: dict | None
) -> TradeChecklist:
    ev = evaluate_checklist(answers, analysis)
    row = TradeChecklist(
        user_id=user.id,
        symbol=symbol,
        answers={k: (answers.get(k) or "")[:1000] for k, _ in QUESTIONS},
        checks=ev["checks"],
        ready=ev["ready"],
    )
    db.add(row)
    db.commit()
    return row


# ------------------------------------------------------------------ bull / bear / risk
def debate(db: Session, user: User, symbol: str) -> dict:
    from app.services import analysis as A
    from app.services import news_desk as N
    from app.services.ai import summarize

    inst = db.get(Instrument, symbol)
    if inst is None:
        raise KeyError(symbol)
    a = N.assess(db, user, inst)
    an = A.analyse(db, user, symbol)
    bull: list[dict] = []
    bear: list[dict] = []
    names = {"macro": "Makro", "micro": "Mikro fundamenti", "news": "Ton vijesti", "cot": "COT pozicioniranje"}
    for k, v in a["components"].items():
        if v is None:
            continue
        (bull if v > 0 else bear if v < 0 else []).append({"text": f"{names[k]} {v:+.1f}", "source": k})
    for r in a["reasons"]:
        if r["tone"] == "good":
            bull.append({"text": r["text"], "source": r["source"], "url": r.get("url")})
        elif r["tone"] == "bad":
            bear.append({"text": r["text"], "source": r["source"], "url": r.get("url")})
    for tf, b in an["bias"].items():
        if b:
            (bull if b["dir"] > 0 else bear).append(
                {
                    "text": f"{tf}: cijena gleda prema {'gornjoj' if b['dir'] > 0 else 'donjoj'} likvidnosti",
                    "source": "tehnika",
                }
            )
    risk = [{"text": t, "source": "pravila"} for t in a["risks"]]
    g = an["risk"]["guard"]
    risk.append(
        {"text": f"Dnevni limit: {g['used_today'] * 100:.1f} % od 2 % ({g['reason']})", "source": "čuvar rizika"}
    )
    risk.append({"text": a["allocation"]["rule"], "source": "čuvar rizika"})
    verdict = (
        "ODOBRENO ZA RAZMATRANJE"
        if g["allowed"] and a["confidence"] != "niska" and (bull or bear)
        else "NE (premalo podataka ili limit)"
    )
    facts = {
        "instrument": symbol,
        "bik": "; ".join(b["text"] for b in bull[:6]) or None,
        "medvjed": "; ".join(b["text"] for b in bear[:6]) or None,
        "rizik": "; ".join(r["text"] for r in risk[:4]),
        "ukupna_ocjena_vijesti_i_fundamenata": a["total"],
        "sigurnost": a["confidence"],
    }
    summary = summarize(
        db, "debate", {"zadatak": "Sažmi debatu bika i medvjeda samo iz ovih činjenica.", "facts": facts}
    )
    return {
        "symbol": symbol,
        "bull": bull,
        "bear": bear,
        "risk": risk,
        "verdict": verdict,
        "summary": summary,
        "is_demo": a["is_demo"] or an["is_demo"],
        "validated": False,
    }
