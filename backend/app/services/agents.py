"""Agentski stol (krug 28, predregistriran u docs/EXPERIMENTS.md): Bik, Medvjed, Risk manager i Sudac.

Svi "agenti" su fiksna pravila nad dubinskom analizom (app.services.deep) — bez plaćenog LLM-a, bez izvršavanja naloga.
Svaka presuda se sprema i mjeri papirnato (cilj / poništenje / istek na satnim svijećama), uz kontrolu bacanjem novčića.
Težine i pragovi se NE mijenjaju; promjena = novi krug.
"""

from __future__ import annotations

import hashlib
import math
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentVerdict, User
from app.services import deep as D
from app.services import prop as P
from app.services.market import get_series

ROUND = 28
THRESHOLD = 4  # |bull - bear| needed for a direction
HEAVY = {"Order flow (5D profil)": 2, "Makro (FRED)": 2}  # every other factor weighs 1
UPDOWN_MIN = 0.6
HORIZON_DAYS = 7  # calendar days (≈ 5 trading days)
COST_R = 0.05
MIN_N = 100
DESK = ["EURUSD", "GBPUSD", "XAUUSD", "BTCUSDT", "ETHUSDT", "SPY", "VWCE", "AAPL"]
WORD = {1: "KUPI", -1: "PRODAJ", 0: "BEZ"}


# ------------------------------------------------------------------ agents
def argue(d: dict) -> tuple[list[dict], list[dict]]:
    """Bik i Medvjed: svaki skupi argumente za svoju stranu iz dubinske analize (fiksne težine)."""
    bull: list[dict] = []
    bear: list[dict] = []
    seen: set[str] = set()
    for side in ("short", "long"):
        for f in d["synthesis"][side]["factors"]:
            if f["name"] in seen or not f["dir"]:
                continue
            seen.add(f["name"])
            arg = {"name": f["name"], "w": HEAVY.get(f["name"], 1), "text": f["text"], "horizon": side}
            (bull if f["dir"] > 0 else bear).append(arg)
    o = d["pillars"]["options"]
    if o.get("dir"):
        why = o.get("why")
        text = why[0] if isinstance(why, list) and why else "opcije"
        (bull if o["dir"] > 0 else bear).append({"name": "Opcije (Deribit)", "w": 1, "text": text, "horizon": "short"})
    ud = d["stats"].get("updown")
    if ud and ud.get("p_up_first") is not None:
        p = ud["p_up_first"]
        if p >= UPDOWN_MIN:
            bull.append(
                {
                    "name": "Vjerojatnost: prvo gore",
                    "w": 1,
                    "text": f"{p * 100:.0f} % do {ud['up']['name']}",
                    "horizon": "short",
                }
            )
        elif 1 - p >= UPDOWN_MIN:
            bear.append(
                {
                    "name": "Vjerojatnost: prvo dolje",
                    "w": 1,
                    "text": f"{(1 - p) * 100:.0f} % do {ud['down']['name']}",
                    "horizon": "short",
                }
            )
    return bull, bear


def risk_manager(
    d: dict, direction: int, plan: dict | None, db: Session | None, user: User | None, now: datetime
) -> tuple[list[str], list[str]]:
    """(veto razlozi, napomene). Bilo koji veto → BEZ POZICIJE."""
    veto: list[str] = []
    notes: list[str] = []
    if d.get("is_demo"):
        veto.append("Dio podataka je DEMO — presuda se ne smije koristiti.")
    soon = [
        c
        for c in d["pillars"]["macro"].get("calendar", [])
        if datetime.fromisoformat(c["time"]) <= now + timedelta(hours=24)
    ]
    if soon:
        veto.append(f"Važna objava u idućih 24 h: {soon[0]['title']} ({', '.join(soon[0]['ccy'])}).")
    if direction and plan:
        rr = _rr(d["price"], plan["target"], plan["invalidation"])
        if rr is None or rr < 1:
            veto.append(f"Omjer nagrada/rizik {rr:.2f} < 1." if rr is not None else "Nema valjanog cilja i poništenja.")
        else:
            notes.append(f"Omjer nagrada/rizik {rr:.2f}.")
    if db is not None and user is not None:
        ok, why, _ = P.gate(db, user, d["symbol"], now)
        if not ok:
            veto.append(f"Prop-firm zaštita: {why}")
        if direction and plan:
            line = P.size_line(user, d["symbol"], d["asset_class"], d["price"], plan["invalidation"], P.eurusd(db))
            if line:
                notes.append("Veličina pozicije" + line.replace(" · veličina", ":"))
    sd = d["stats"].get("sigma_d_pct")
    if sd:
        notes.append(f"Dnevna volatilnost {sd:.2f} % — poništenje dalje od pola dnevnog pomaka.")
    from app.services.vol_forecast import risk_note

    vn = risk_note(d["symbol"])
    if vn:
        notes.append(vn)
    return veto, notes


def _rr(price: float | None, target: float | None, stop: float | None) -> float | None:
    if not price or target is None or stop is None or stop == price:
        return None
    return abs(target - price) / abs(price - stop)


def judge(d: dict, bull: list[dict], bear: list[dict]) -> tuple[int, float, float, dict | None]:
    b, m = float(sum(a["w"] for a in bull)), float(sum(a["w"] for a in bear))
    net = b - m
    direction = 1 if net >= THRESHOLD else -1 if net <= -THRESHOLD else 0
    plan = None
    sd = d["stats"].get("sigma_d_pct")
    if direction and d.get("price") and sd:
        plan = D.plan(direction, d["price"], d["levels"], sd / 100, 5)
    return direction, b, m, plan


def debate(d: dict, db: Session | None = None, user: User | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    bull, bear = argue(d)
    direction, b, m, plan = judge(d, bull, bear)
    veto, notes = risk_manager(d, direction, plan, db, user, now)
    verdict = WORD[direction] if direction and not veto else "BEZ"
    net = b - m
    if not direction:
        why = f"Bik {b:g} : Medvjed {m:g} → neto {net:+g}, prag je ±{THRESHOLD}. Argumenti nisu dovoljno jaki."
    elif veto:
        why = f"Bik {b:g} : Medvjed {m:g} → neto {net:+g} ({WORD[direction]}), ali Risk manager stavlja veto."
    else:
        why = f"Bik {b:g} : Medvjed {m:g} → neto {net:+g} ≥ {THRESHOLD}: {WORD[direction]}."
    return {
        "symbol": d["symbol"],
        "name": d["name"],
        "asset_class": d["asset_class"],
        "price": d["price"],
        "is_demo": d["is_demo"],
        "bull": {"score": b, "args": sorted(bull, key=lambda a: -a["w"])},
        "bear": {"score": m, "args": sorted(bear, key=lambda a: -a["w"])},
        "risk": {"veto": veto, "notes": notes},
        "judge": {
            "direction": direction,
            "verdict": verdict,
            "net": net,
            "threshold": THRESHOLD,
            "why": why,
            "plan": plan,
            "rr": _rr(d["price"], plan["target"], plan["invalidation"]) if plan else None,
        },
        "agreement": d["agreement"],
        "round": ROUND,
        "validated": False,
        "note": D.DISCLAIMER + " Agenti su fiksna pravila (bez AI-ja); svaka presuda se papirnato mjeri u krugu 28.",
    }


# ------------------------------------------------------------------ recording and outcomes
def record(db: Session, res: dict, source: str, user: User | None, now: datetime | None = None) -> AgentVerdict:
    now = now or datetime.now(UTC)
    day = now.date().isoformat()
    uid = user.id if (user is not None and source == "user") else None
    q = select(AgentVerdict).where(
        AgentVerdict.symbol == res["symbol"], AgentVerdict.day == day, AgentVerdict.source == source
    )
    q = q.where(AgentVerdict.user_id.is_(None) if uid is None else AgentVerdict.user_id == uid)
    old = db.scalars(q).first()
    if old is not None:
        return old
    j = res["judge"]
    plan = j["plan"] or {}
    v = AgentVerdict(
        user_id=uid,
        source=source,
        symbol=res["symbol"],
        day=day,
        price=float(res["price"] or 0),
        direction=j["direction"],
        verdict=j["verdict"],
        vetoed=bool(j["direction"] and res["risk"]["veto"]),
        bull=res["bull"]["score"],
        bear=res["bear"]["score"],
        target=plan.get("target"),
        invalidation=plan.get("invalidation"),
        rr=j["rr"],
        detail={
            "bull": res["bull"]["args"],
            "bear": res["bear"]["args"],
            "veto": res["risk"]["veto"],
            "why": j["why"],
            "round": ROUND,
        },
        is_demo=bool(res["is_demo"]),
        status="open" if j["direction"] and plan else "none",
        created_at=now,
    )
    db.add(v)
    db.commit()
    return v


def coin(vid: int) -> int:
    return 1 if hashlib.sha256(f"agent-{vid}".encode()).digest()[0] & 1 else -1


def walk(
    bars: list, start: datetime, price: float, direction: int, target: float, stop: float, now: datetime
) -> tuple[str, float] | None:
    """(ishod, R) ili None dok je presuda još otvorena."""
    risk = abs(price - stop)
    if risk <= 0:
        return "istek", 0.0
    end = start + timedelta(days=HORIZON_DAYS)
    last = None
    for c in bars:
        ts = c.ts if c.ts.tzinfo else c.ts.replace(tzinfo=UTC)
        if ts < start or ts >= end:
            continue
        last = c
        hit_s = c.low <= stop if direction > 0 else c.high >= stop
        hit_t = c.high >= target if direction > 0 else c.low <= target
        if hit_s:  # stop first, also when both are inside one bar (conservative)
            return "poništenje", -1.0
        if hit_t:
            return "cilj", abs(target - price) / risk
    if now < end or last is None:
        return None
    return "istek", direction * (last.close - price) / risk


def evaluate(db: Session, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    rows = db.scalars(select(AgentVerdict).where(AgentVerdict.status == "open")).all()
    closed = 0
    cache: dict[str, list] = {}
    for v in rows:
        if v.target is None or v.invalidation is None or not v.direction:
            v.status = "none"
            continue
        if v.symbol not in cache:
            res = get_series(db, v.symbol, "1h", 300)
            cache[v.symbol] = res.candles if res.status == "ok" else []
        start = v.created_at if v.created_at.tzinfo else v.created_at.replace(tzinfo=UTC)
        out = walk(cache[v.symbol], start, v.price, v.direction, v.target, v.invalidation, now)
        if out is None:
            continue
        c = coin(v.id)
        if c == v.direction:
            ctrl = out
        else:  # mirror: same distances, opposite side
            ctrl = walk(
                cache[v.symbol], start, v.price, c, 2 * v.price - v.target, 2 * v.price - v.invalidation, now
            ) or (
                "istek",
                0.0,
            )
        v.outcome, v.r = out[0], out[1] - COST_R
        v.control_r = ctrl[1] - COST_R
        v.status, v.closed_at = "closed", now
        closed += 1
    db.commit()
    return closed


# ------------------------------------------------------------------ statistics (pre-registered test)
def _p_one_sided(x: np.ndarray) -> float | None:
    if len(x) < 3:
        return None
    sd = float(np.std(x, ddof=1))
    if sd == 0:
        return 0.0 if float(np.mean(x)) > 0 else 1.0
    z = float(np.mean(x)) / (sd / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))  # normal approximation (n ≥ 100 at decision time)


def _p_welch(a: np.ndarray, b: np.ndarray) -> float | None:
    if len(a) < 3 or len(b) < 3:
        return None
    se = math.sqrt(float(np.var(a, ddof=1)) / len(a) + float(np.var(b, ddof=1)) / len(b))
    if se == 0:
        return None
    z = (float(np.mean(a)) - float(np.mean(b))) / se
    return 0.5 * math.erfc(z / math.sqrt(2))


def summarize(rows: list[AgentVerdict]) -> dict:
    r = np.array([v.r for v in rows if v.r is not None], dtype=np.float64)
    c = np.array([v.control_r for v in rows if v.control_r is not None], dtype=np.float64)
    if not len(r):
        return {"n": 0}
    wins, losses = r[r > 0], r[r <= 0]
    pf = float(wins.sum() / -losses.sum()) if losses.sum() < 0 else None
    wr = float(len(wins) / len(r))
    return {
        "n": int(len(r)),
        "mean_r": float(r.mean()),
        "sum_r": float(r.sum()),
        "win_rate": wr,
        "pf": pf,
        "p": _p_one_sided(r),
        "control_mean_r": float(c.mean()) if len(c) else None,
        "p_vs_control": _p_welch(r, c),
        "suspicious": bool((pf is not None and pf > 2) or wr > 0.7) and len(r) >= 30,
    }


def report(db: Session, user: User | None = None) -> dict:
    allv = db.scalars(select(AgentVerdict).order_by(AgentVerdict.created_at.desc())).all()
    prim = [v for v in allv if v.source == "worker" and v.status == "closed" and not v.vetoed and not v.is_demo]
    vet = [v for v in allv if v.source == "worker" and v.status == "closed" and v.vetoed and not v.is_demo]
    s = summarize(prim)
    n = s["n"]
    if n < MIN_N:
        state, text = "premalo", f"{n}/{MIN_N} zatvorenih presuda — prerano za zaključak."
    elif s["suspicious"]:
        state, text = "greska", "PF > 2 ili pogodak > 70 % — tretira se kao greška u mjerenju, provjeriti."
    elif (s["p"] or 1) < 0.05 and (s["p_vs_control"] or 1) < 0.05 and s["mean_r"] > 0:
        state, text = "prolaz", "Kriterij kruga 28 ispunjen (Ø R > 0, p < 0,05, bolje od kontrole)."
    else:
        state, text = "pad", "Kriterij kruga 28 nije ispunjen."
    mine = [v for v in allv if user is not None and v.user_id == user.id][:20]
    recent = [v for v in allv if v.source == "worker"][:40]
    return {
        "round": ROUND,
        "state": state,
        "text": text,
        "primary": s,
        "vetoed": summarize(vet),
        "counts": {
            "total": len(allv),
            "open": sum(1 for v in allv if v.status == "open"),
            "directional": sum(1 for v in allv if v.direction),
        },
        "criteria": f"≥ {MIN_N} zatvorenih ne-vetiranih presuda radnika; "
        "Ø R > 0 (p < 0,05) i bolje od kontrole (p < 0,05).",
        "recent": [_row(v) for v in recent],
        "mine": [_row(v) for v in mine],
        "desk": DESK,
        "validated": state == "prolaz",
    }


def _row(v: AgentVerdict) -> dict:
    return {
        "id": v.id,
        "time": v.created_at.isoformat(),
        "symbol": v.symbol,
        "verdict": v.verdict,
        "direction": v.direction,
        "vetoed": v.vetoed,
        "bull": v.bull,
        "bear": v.bear,
        "price": v.price,
        "target": v.target,
        "invalidation": v.invalidation,
        "status": v.status,
        "outcome": v.outcome,
        "r": v.r,
        "is_demo": v.is_demo,
    }


# ------------------------------------------------------------------ entry points
def for_symbol(db: Session, user: User, symbol: str) -> dict:
    d = D.deep(db, user, symbol)
    res = debate(d, db, user)
    v = record(db, res, "user", user)
    res["recorded_id"] = v.id
    return res


def run(db: Session) -> dict:
    """Worker job (daily): close finished verdicts, then one verdict per desk element (primary measured set)."""
    closed = evaluate(db)
    users = list(db.scalars(select(User)))
    if not users:
        return {"closed": closed, "recorded": 0}
    made = 0
    for sym in DESK:
        try:
            d = D.deep(db, users[0], sym)
        except KeyError:
            continue
        record(db, debate(d), "worker", None)
        made += 1
    return {"closed": closed, "recorded": made}


def job_evaluate(db: Session) -> dict:
    return {"closed": evaluate(db)}
