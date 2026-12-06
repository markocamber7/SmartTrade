"""Round 39: the seven-agent council. One recommendation (UZMI / PRESKOČI) per new signal. Signals and push only.

Atlas (macro) · Lumen (news lock) · Hydra (grade against rules) · Sentinel (risk, per user) · Hephaestus (plan) ·
Mnemosyne (journal) · Hermes (final call: Claude when enabled, a fixed rule otherwise). Hermes cannot overrule a veto.
Pre-registered in docs/EXPERIMENTS.md (Krug 39).
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import NotificationLog, TradeSignal, User
from app.services import prop as P
from app.services.notifier import notify

ROUND = 39
NEWS_MIN = 15
RR_MIN = 1.5
LOOKBACK_H = 6  # signals created in the last hours get a council verdict
MIN_TAKE, MIN_SKIP = 50, 20
DISCLAIMER = "Informativno, nije financijski savjet."
TAKE, SKIP = "UZMI", "PRESKOČI"


def _dir(sig: TradeSignal) -> int:
    return 1 if sig.direction == "long" else -1


def _deep(db: Session, symbol: str) -> dict | None:
    from app.services import deep as D

    user = db.scalars(select(User).order_by(User.id)).first()
    if user is None:
        return None
    try:
        return D.deep(db, user, symbol, fetch=False)
    except Exception:  # noqa: BLE001 - a missing analysis only weakens Atlas/Hydra, it never blocks the council
        return None


# ------------------------------------------------------------------ the agents
def atlas(d: dict | None, direction: int) -> dict[str, Any]:
    m = (d or {}).get("pillars", {}).get("macro") or {}
    md = m.get("dir")
    if md is None:
        return {"agent": "Atlas", "role": "makro", "stance": "nema podataka", "score": 0, "text": "nema podataka"}
    stance = "za" if md == direction else "protiv" if md == -direction else "neutralno"
    sc = m.get("score")
    text = f"makro ocjena {sc:+.2f}" if isinstance(sc, int | float) else "makro ocjena"
    return {"agent": "Atlas", "role": "makro", "stance": stance, "score": md * direction, "text": f"{text}: {stance}"}


def lumen(db: Session, symbol: str, now: datetime) -> dict[str, Any]:
    ev = P.news_block(db, symbol, NEWS_MIN, now)
    if ev is None:
        return {"agent": "Lumen", "role": "vijesti", "veto": False, "text": f"nema važne vijesti u ±{NEWS_MIN} min"}
    at = ev.published_at if ev.published_at.tzinfo else ev.published_at.replace(tzinfo=UTC)
    mins = int((at - now).total_seconds() // 60)
    when = f"za {mins} min" if mins >= 0 else f"prije {-mins} min"
    return {"agent": "Lumen", "role": "vijesti", "veto": True, "text": f"stol zaključan: {ev.title[:70]} ({when})"}


def hydra(sig: TradeSignal, d: dict | None) -> dict[str, Any]:
    checks = []
    if sig.is_demo or sig.entry is None or sig.stop is None:
        return {
            "agent": "Hydra",
            "role": "ocjena",
            "grade": "C",
            "veto": True,
            "checks": [],
            "text": "DEMO podaci ili nema ulaza/stopa",
        }
    rr = sig.rr
    checks.append({"name": f"RR ≥ {RR_MIN}", "ok": rr is not None and rr >= RR_MIN, "value": rr})
    net = None
    if d is not None:
        from app.services import agents as AG

        try:
            bull, bear = AG.argue(d)
            net = sum(a["w"] for a in bull) - sum(a["w"] for a in bear)
        except (KeyError, TypeError):  # incomplete analysis: the check simply fails
            net = None
    agrees = net is not None and net * _dir(sig) > 0
    checks.append({"name": "Agentski stol u smjeru signala", "ok": agrees, "value": net})
    checks.append({"name": "strategija prošla backtest", "ok": bool(sig.validated), "value": sig.strategy})
    pts = sum(bool(c["ok"]) for c in checks)
    grade = "A" if pts == 3 else "B" if pts == 2 else "C"
    text = f"ocjena {grade} ({pts}/3)" + (": ne zadovoljava pravila, veto" if grade == "C" else "")
    return {"agent": "Hydra", "role": "ocjena", "grade": grade, "veto": grade == "C", "checks": checks, "text": text}


def sentinel(db: Session, user: User, symbol: str, now: datetime) -> dict[str, Any]:
    st = P.status(db, user, symbol, now, force=True)
    r = st["rules"]
    limits = (
        f"rizik {r['risk_pct']} %, {r['max_trades_day']} trgovine/dan, {r['max_losses_row']} gubitka zaredom = kraj"
    )
    if st["allowed"]:
        return {"agent": "Sentinel", "role": "rizik", "veto": False, "text": f"unutar limita ({limits})"}
    why = "; ".join(x["text"] for x in st["reasons"])
    return {"agent": "Sentinel", "role": "rizik", "veto": True, "text": f"{why} ({limits})"}


def hephaestus(db: Session, sig: TradeSignal, user: User | None) -> dict[str, Any]:
    plan = {"entry": sig.entry, "stop": sig.stop, "target": sig.target, "rr": sig.rr}
    size = ""
    if user is not None:
        size = P.size_line(user, sig.symbol, P.asset_class_of(db, sig.symbol), sig.entry, sig.stop, P.eurusd(db))
    fmt = lambda v: "—" if v is None else f"{v:.5f}" if abs(v) < 100 else f"{v:,.2f}"  # noqa: E731
    text = f"ulaz {fmt(sig.entry)} · SL {fmt(sig.stop)} · TP {fmt(sig.target)}"
    if sig.rr is not None:
        text += f" · RR {sig.rr:.1f}"
    return {"agent": "Hephaestus", "role": "plan", "plan": plan, "size": size.strip(" ·"), "text": text + size}


# ------------------------------------------------------------------ Hermes
def llm_enabled() -> bool:
    return bool(get_settings().anthropic_api_key) and os.environ.get("COUNCIL_LLM", "0") == "1"


HERMES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": [TAKE, SKIP]},
        "confidence": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "reason": {"type": "string"},
    },
    "required": ["decision", "confidence", "reason"],
    "additionalProperties": False,
}

HERMES_SYSTEM = """Ti si Hermes, voditelj stola u aplikaciji SmartTrade. Dobiješ izvještaje agenata o jednom signalu
(makro, vijesti, ocjena prema pravilima, plan naloga) i odlučiš UZMI ili PRESKOČI. Pravila:
- Koristi samo podatke iz JSON-a; ne izmišljaj cijene ni događaje.
- Ako podatak nedostaje, tretiraj ga kao nesigurnost, ne kao argument za.
- Kad si u dvojbi, PRESKOČI. Bolje propustiti trgovinu nego uzeti lošu.
- Razlog: jedna kratka rečenica na hrvatskom. Ne obećavaj zaradu. Nalog se ne šalje; korisnik sam odobrava."""


def rule_call(hy: dict[str, Any], at: dict[str, Any]) -> tuple[str, int, str]:
    if hy["grade"] == "A":
        return TAKE, 4, "Ocjena A prema pravilima."
    if hy["grade"] == "B" and at["stance"] != "protiv":
        return TAKE, 3, f"Ocjena B, makro {at['stance']}."
    return SKIP, 3, f"Ocjena {hy['grade']}, makro {at['stance']}: nedovoljno za ulaz."


def hermes_llm(payload: dict[str, Any], client: Any = None) -> dict[str, Any] | None:
    import anthropic

    s = get_settings()
    client = client or anthropic.Anthropic(api_key=s.anthropic_api_key)
    try:
        resp = client.beta.messages.create(
            model=s.anthropic_model,
            max_tokens=2000,
            system=[{"type": "text", "text": HERMES_SYSTEM, "cache_control": {"type": "ephemeral"}}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": HERMES_SCHEMA}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)}],
        )
    except anthropic.RateLimitError:
        return None
    except anthropic.APIStatusError as exc:
        print(f"[council] API error {exc.status_code}")
        return None
    except anthropic.APIConnectionError:
        return None
    if resp.stop_reason in ("refusal", "max_tokens"):
        return None
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    try:
        out = json.loads(text)
    except json.JSONDecodeError:
        return None
    if out.get("decision") not in (TAKE, SKIP):
        return None
    return out


def hermes(reports: dict[str, dict[str, Any]], sig: TradeSignal, client: Any = None) -> dict[str, Any]:
    vetoes = [r["agent"] for r in reports.values() if r.get("veto")]
    if vetoes:
        return {
            "agent": "Hermes",
            "role": "odluka",
            "decision": SKIP,
            "confidence": 5,
            "by": "veto",
            "text": f"Veto: {', '.join(vetoes)}. Bez pregovora.",
        }
    if llm_enabled() or client is not None:
        payload = {"signal": {"symbol": sig.symbol, "direction": sig.direction, "strategy": sig.strategy}, **reports}
        out = hermes_llm(payload, client)
        if out is not None:
            return {
                "agent": "Hermes",
                "role": "odluka",
                "decision": out["decision"],
                "confidence": int(out["confidence"]),
                "by": "Claude",
                "text": str(out["reason"])[:240],
            }
    dec, conf, why = rule_call(reports["hydra"], reports["atlas"])
    return {"agent": "Hermes", "role": "odluka", "decision": dec, "confidence": conf, "by": "pravilo", "text": why}


# ------------------------------------------------------------------ council
def convene(db: Session, sig: TradeSignal, now: datetime | None = None, client: Any = None) -> dict[str, Any]:
    """Shared verdict (no Sentinel: that one is per user). Stored in sig.meta['council'] (Mnemosyne)."""
    now = now or datetime.now(UTC)
    d = _deep(db, sig.symbol)
    reports = {
        "atlas": atlas(d, _dir(sig)),
        "lumen": lumen(db, sig.symbol, now),
        "hydra": hydra(sig, d),
        "hephaestus": hephaestus(db, sig, None),
    }
    h = hermes(reports, sig, client)
    rec = {"round": ROUND, "at": now.isoformat(), "decision": h["decision"], "reports": reports, "hermes": h}
    sig.meta = {**(sig.meta or {}), "council": rec}
    db.commit()
    return rec


def for_user(db: Session, sig: TradeSignal, user: User, now: datetime | None = None) -> dict[str, Any]:
    """The shared verdict plus this user's Sentinel and position size."""
    now = now or datetime.now(UTC)
    rec = (sig.meta or {}).get("council")
    if rec is None:
        rec = convene(db, sig, now)
    se = sentinel(db, user, sig.symbol, now)
    he = hephaestus(db, sig, user)
    decision = SKIP if se["veto"] else rec["decision"]
    return {**rec, "decision": decision, "shared_decision": rec["decision"], "sentinel": se, "hephaestus": he}


def _title(sig: TradeSignal, decision: str) -> str:
    arrow = "▲ KUPNJA" if sig.direction == "long" else "▼ PRODAJA"
    tag = "" if sig.validated else "NEPOTVRĐENO · "
    return f"{tag}Vijeće: {decision} · {sig.symbol} {arrow}"


def run(db: Session, now: datetime | None = None, client: Any = None) -> dict[str, Any]:
    """Worker job (every 5 min): convene on new signals, push one decision to each user. Never orders."""
    now = now or datetime.now(UTC)
    since = now - timedelta(hours=LOOKBACK_H)
    sigs = db.scalars(
        select(TradeSignal).where(
            TradeSignal.created_at >= since,
            TradeSignal.is_demo.is_(False),
            TradeSignal.entry.is_not(None),
            TradeSignal.stop.is_not(None),
        )
    ).all()
    users = list(db.scalars(select(User).where(User.active.is_(True))))
    made = sent = 0
    for sig in sigs:
        if (sig.meta or {}).get("council") is None:
            convene(db, sig, now, client)
            made += 1
        for u in users:
            if sig.user_id is not None and sig.user_id != u.id:
                continue
            key = f"council:{sig.id}:{u.id}"
            if db.scalar(
                select(NotificationLog.id).where(NotificationLog.user_id == u.id, NotificationLog.dedup_key == key)
            ):
                continue
            v = for_user(db, sig, u, now)
            body = f"{v['hermes']['text']} {v['hephaestus']['text']}"
            if v["sentinel"]["veto"]:
                body = f"Sentinel: {v['sentinel']['text']}. " + body
            body += " Odobri ili preskoči u aplikaciji; nalog se ne šalje. " + DISCLAIMER
            sent += (
                notify(
                    db,
                    u,
                    "COUNCIL",
                    _title(sig, v["decision"]),
                    body,
                    url="/vijece",
                    dedup_key=key,
                )
                == "sent"
            )
    return {"signals": len(sigs), "convened": made, "sent": sent}


# ------------------------------------------------------------------ measurement (pre-registered)
def _welch(a: np.ndarray, b: np.ndarray) -> float | None:
    from app.services.agents import _p_welch

    return _p_welch(a, b)


def measure(db: Session) -> dict[str, Any]:
    rows = db.scalars(select(TradeSignal).where(TradeSignal.result_r.is_not(None))).all()
    take = np.array([r.result_r for r in rows if ((r.meta or {}).get("council") or {}).get("decision") == TAKE], float)
    skip = np.array([r.result_r for r in rows if ((r.meta or {}).get("council") or {}).get("decision") == SKIP], float)
    p = _welch(take, skip) if len(take) >= 2 and len(skip) >= 2 else None
    enough = len(take) >= MIN_TAKE and len(skip) >= MIN_SKIP
    passed = bool(enough and take.mean() > 0 and p is not None and p < 0.05)
    if not enough:
        state = f"premalo: UZMI {len(take)}/{MIN_TAKE}, PRESKOČI {len(skip)}/{MIN_SKIP} zatvorenih"
    else:
        state = "prošlo" if passed else "nije prošlo"
    return {
        "take": {"n": len(take), "mean_r": float(take.mean()) if len(take) else None},
        "skip": {"n": len(skip), "mean_r": float(skip.mean()) if len(skip) else None},
        "p": p,
        "passed": passed,
        "state": state,
        "criteria": f"n(UZMI) ≥ {MIN_TAKE}, n(PRESKOČI) ≥ {MIN_SKIP}, prosjek UZMI > 0, Welch p < 0,05",
    }


def view(db: Session, user: User, limit: int = 30) -> dict[str, Any]:
    from app.services import journal

    sigs = db.scalars(
        select(TradeSignal)
        .where(TradeSignal.is_demo.is_(False), TradeSignal.entry.is_not(None))
        .where((TradeSignal.user_id.is_(None)) | (TradeSignal.user_id == user.id))
        .order_by(TradeSignal.created_at.desc())
        .limit(200)
    ).all()
    sigs = [s for s in sigs if (s.meta or {}).get("council")][:limit]
    decided = journal.decisions_for(db, user, [s.id for s in sigs])
    items = []
    for s in sigs:
        v = for_user(db, s, user)
        items.append(
            {
                "id": s.id,
                "symbol": s.symbol,
                "direction": s.direction,
                "strategy": s.strategy,
                "phase": s.phase,
                "created_at": s.created_at.isoformat(),
                "result_r": s.result_r,
                "validated": s.validated,
                "decision": v["decision"],
                "shared_decision": v["shared_decision"],
                "agents": [
                    v["reports"]["atlas"],
                    v["reports"]["lumen"],
                    v["reports"]["hydra"],
                    v["sentinel"],
                    v["hephaestus"],
                    {
                        "agent": "Mnemosyne",
                        "role": "dnevnik",
                        "text": "zapisano" + (f" · ti: {decided[s.id]['decision']}" if s.id in decided else ""),
                    },
                    v["hermes"],
                ],
                "my_decision": decided.get(s.id),
            }
        )
    return {
        "round": ROUND,
        "items": items,
        "measure": measure(db),
        "hermes": "Claude" if llm_enabled() else "fiksno pravilo (Claude isključen)",
        "discipline": journal.discipline(db, user),
        "validated": False,
        "note": "NEPOTVRĐENO. Vijeće samo preporučuje; nalog se nikad ne šalje. " + DISCLAIMER,
    }
