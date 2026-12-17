"""Moje strategije: each user builds strategies (from replay trades or by hand), backtests them 70/30 and runs them
live as signals to themselves. Orders are never sent (phase 4 locked)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import state
from app.core.db import get_db, session_factory
from app.core.security import audit, current_user
from app.models import TradeSignal, User, UserStrategy
from app.services import backtest_lab as BL
from app.services import history as H
from app.services import strategy_builder as SB
from app.services import user_signals as US

router = APIRouter(prefix="/api/strategies", tags=["strategies"])
DISCLAIMER = "Informativno, nije financijski savjet. Samo signali; aplikacija ne šalje naloge."


@router.get("/markets")
def markets(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {
        **H.markets(db),
        "families": {
            k: {"name": v["name"], "params": v["params"], "intraday_only": k in BL.INTRADAY_ONLY}
            for k, v in BL.FAMILIES.items()
        },
    }


@router.get("/intraday-cfd")
def intraday_cfd(_: User = Depends(current_user)) -> dict:
    """Round 27 (gold, oil, US indices): which HistData files are present and the pre-registered result, if any."""
    from lab import cfd

    return {**cfd.status(), "disclaimer": DISCLAIMER}


@router.get("/chart/{symbol}")
def chart(
    symbol: str,
    tf: str = "H1",
    around: int | None = None,
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Replay window for any market (real prices; the future after `around` is hidden by the screen)."""
    symbol = symbol.upper()
    try:
        df, src = H.window(db, symbol, tf, around)
    except Exception as exc:  # noqa: BLE001 - network: report it, never invent candles
        return {
            "symbol": symbol,
            "tf": tf,
            "status": "no_data",
            "candles": [],
            "source": str(exc)[:120],
            "is_demo": False,
        }
    if df.empty:
        return {"symbol": symbol, "tf": tf, "status": "no_data", "candles": [], "source": src, "is_demo": False}
    candles = [
        {
            "time": int(ts.timestamp()),
            "open": float(r.open),
            "high": float(r.high),
            "low": float(r.low),
            "close": float(r.close),
        }
        for ts, r in df.iterrows()
    ]
    return {"symbol": symbol, "tf": tf, "status": "ok", "candles": candles, "source": src, "is_demo": False}


def _row(db: Session, st: UserStrategy, full: bool = False) -> dict:
    bt = st.backtest or {}
    out = {
        "id": st.id,
        "name": st.name,
        "family": st.family,
        "family_name": BL.FAMILIES.get(st.family, {}).get("name", st.family),
        "params": st.params,
        "ui_params": st.ui_params,
        "symbols": st.symbols,
        "market": st.market,
        "tf": st.tf,
        "status": st.status,
        "source": st.source,
        "rules": (st.rules_text or "").split("\n") if st.rules_text else [],
        "created_at": st.created_at.isoformat() if st.created_at else None,
        "activated_at": st.activated_at.isoformat() if st.activated_at else None,
        "backtest_status": bt.get("status", "none"),
        "oos": bt.get("out_of_sample"),
        "oos_pass": bt.get("oos_pass"),
        "suspicious": bt.get("suspicious") or [],
        "job": state.get(f"us_job:{st.id}") if bt.get("status") == "running" else None,
        "forward": US.forward(db, st),
        "validated": False,
    }
    if full:
        out["backtest"] = bt
        sig = db.scalars(
            select(TradeSignal)
            .where(TradeSignal.strategy_id == st.id)
            .order_by(TradeSignal.created_at.desc())
            .limit(100)
        ).all()
        out["signals"] = [
            {
                "id": s.id,
                "symbol": s.symbol,
                "direction": s.direction,
                "phase": s.phase,
                "entry": s.entry,
                "stop": s.stop,
                "target": s.target,
                "rr": s.rr,
                "result_r": s.result_r,
                "time": (s.meta or {}).get("bar_t"),
                "created_at": s.created_at.isoformat(),
            }
            for s in sig
        ]
    return out


def _mine(db: Session, user: User, sid: int) -> UserStrategy:
    st = db.get(UserStrategy, sid)
    if st is None or st.user_id != user.id:
        raise HTTPException(404, "Nema strategije")
    return st


def _start_backtest(st_id: int) -> str:
    def fn(job: str, sid: int) -> dict:
        with session_factory()() as db:
            st = db.get(UserStrategy, sid)
            if st is None:
                return {"status": "deleted"}

            def prog(x: float, msg: str) -> None:
                BL._job_set(job, progress=round(0.05 + 0.9 * x, 3), message=msg)

            res = BL.clean(SB.backtest(db, st.family, st.params, list(st.symbols or []), prog))
            st.backtest = {**res, "at": datetime.now(UTC).isoformat()}
            db.commit()
            return {"status": res.get("status"), "strategy": sid}

    job = BL.start("strategy_backtest", fn, st_id)
    state.put(f"us_job:{st_id}", job)
    return job


class StrategyIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    family: str
    params: dict = Field(default_factory=dict)  # UI params (izlaz, session, …) incl. learned f_ filters
    symbols: list[str] = Field(min_length=1, max_length=8)
    source: str = Field(default="manual", pattern="^(manual|replay|knowledge)$")
    rules: list[str] = Field(default_factory=list, max_length=20)


def _create(db: Session, user: User, body: StrategyIn) -> UserStrategy:
    if body.family not in BL.FAMILIES:
        raise HTTPException(400, "Nepoznata strategija")
    syms = [s.upper() for s in body.symbols]
    mk = [H.market(db, s) for s in syms]
    if any(m is None for m in mk):
        raise HTTPException(400, "Nepoznat simbol")
    intraday = {m.intraday for m in mk if m}
    if len(intraday) > 1:
        raise HTTPException(400, "Ne miješaj unutardnevna i samo-dnevna tržišta u jednoj strategiji")
    try:
        cfg, ui = SB.config_for(body.family, body.params, mk[0])  # type: ignore[arg-type]
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    rules = body.rules or BL.rules_text(body.family, ui) or SB.generic_rules({"family": body.family, "params": ui})
    st = UserStrategy(
        user_id=user.id,
        name=body.name.strip(),
        family=body.family,
        params=cfg.params,
        ui_params=ui,
        symbols=syms,
        market="+".join(sorted({m.kind for m in mk if m})),
        tf=cfg.entry_tf,
        backtest={"status": "running"},
        rules_text="\n".join(rules),
        status="draft",
        source=body.source,
    )
    db.add(st)
    db.commit()
    audit(db, user, "strategija_spremljena", {"id": st.id, "ime": st.name, "obitelj": st.family, "tržišta": syms})
    _start_backtest(st.id)
    db.refresh(st)
    return st


@router.get("")
def mine(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(UserStrategy).where(UserStrategy.user_id == user.id).order_by(UserStrategy.id)).all()
    return {
        "items": [_row(db, s) for s in rows],
        "max_active": US.MAX_ACTIVE,
        "unlock": US.UNLOCK,
        "disclaimer": DISCLAIMER,
    }


@router.post("")
def create(body: StrategyIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _row(db, _create(db, user, body), full=True)


class FromAnalysisIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    params: dict | None = None  # optional: one of the "top" settings instead of the best


@router.post("/from-analysis")
def from_analysis(body: FromAnalysisIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    a = state.get(f"bt_analysis:{user.id}") or {}
    s = a.get("strategy")
    if a.get("status") != "ok" or not s:
        raise HTTPException(400, "Prvo generiraj strategiju iz svojih tradeova")
    syms = s.get("symbols") or a.get("symbols") or ["EURUSD", "GBPUSD"]
    rules = s.get("rules") if body.params is None else []
    return _row(
        db,
        _create(
            db,
            user,
            StrategyIn(
                name=body.name,
                family=s["family"],
                params=body.params or s["params"],
                symbols=syms,
                source="replay",
                rules=rules or [],
            ),
        ),
        full=True,
    )


@router.get("/{sid}")
def detail(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _row(db, _mine(db, user, sid), full=True)


class PatchIn(BaseModel):
    status: str | None = Field(default=None, pattern="^(active|paused)$")
    name: str | None = Field(default=None, min_length=1, max_length=120)


@router.patch("/{sid}")
def patch(sid: int, body: PatchIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    st = _mine(db, user, sid)
    if body.name:
        st.name = body.name.strip()
    if body.status == "active" and st.status != "active":
        n = (
            db.scalar(
                select(func.count())
                .select_from(UserStrategy)
                .where(UserStrategy.user_id == user.id, UserStrategy.status == "active")
            )
            or 0
        )
        if n >= US.MAX_ACTIVE:
            raise HTTPException(400, f"Najviše {US.MAX_ACTIVE} aktivnih strategija po korisniku")
        st.status = "active"
        if st.activated_at is None:
            st.activated_at = datetime.now(UTC)  # forward test counts only signals after the first activation
    elif body.status == "paused":
        st.status = "paused"
    db.commit()
    if body.status:
        audit(
            db,
            user,
            f"signali_{'uključeni' if body.status == 'active' else 'pauzirani'}",
            {"id": st.id, "ime": st.name},
        )
    return _row(db, st, full=True)


@router.post("/{sid}/backtest")
def rerun(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    st = _mine(db, user, sid)
    st.backtest = {**(st.backtest or {}), "status": "running"}
    db.commit()
    return {"job": _start_backtest(st.id)}


@router.delete("/{sid}")
def delete(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    st = _mine(db, user, sid)
    name = st.name
    db.delete(st)
    db.commit()
    audit(db, user, "strategija_obrisana", {"id": sid, "ime": name})
    return {"deleted": sid}


# ------------------------------------------------------------------ blind challenges (same day for everybody)
CH_KEY = "challenges"
ch_router = APIRouter(prefix="/api/challenges", tags=["challenges"])


class ChallengeIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    symbol: str
    tf: str = "M15"
    around: int | None = None


def _challenges() -> list[dict]:
    return list(state.get(CH_KEY, []) or [])


def _results(db: Session, cid: str) -> list[dict]:
    from app.models import ManualTrade

    tag = f"izazov:{cid}"
    names = {u.id: u.name for u in db.scalars(select(User))}
    per: dict[int, list[float]] = {}
    for t in db.scalars(select(ManualTrade)):
        if tag in (t.tags or []) and (t.outcome or {}).get("r") is not None:
            per.setdefault(t.user_id, []).append(float(t.outcome["r"]))
    out = [
        {
            "user": names.get(uid, "?"),
            "user_id": uid,
            "n": len(rs),
            "sum_r": round(sum(rs), 2),
            "mean_r": round(sum(rs) / len(rs), 3),
            "win": round(sum(1 for r in rs if r > 0) / len(rs), 2),
        }
        for uid, rs in per.items()
    ]
    return sorted(out, key=lambda r: -r["sum_r"])


@ch_router.get("")
def challenges(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    items = []
    for c in reversed(_challenges()):
        res = _results(db, c["id"])
        mine = next((r for r in res if r["user_id"] == user.id), None)
        items.append({**c, "participants": len(res), "mine": mine})
    return {"items": items, "is_admin": user.is_admin}


@ch_router.post("")
def create_challenge(body: ChallengeIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    import random
    import secrets

    from app.core.security import admin_user

    admin_user(user)
    m = H.market(db, body.symbol.upper())
    if m is None or body.tf not in m.tfs:
        raise HTTPException(400, "Nepoznato tržište ili TF")
    around = body.around
    if around is None:  # a random weekday inside the market's history (nobody knows the day)
        lo = int(datetime.fromisoformat(m.start).replace(tzinfo=UTC).timestamp()) + 14 * 86400
        hi = int((datetime.fromisoformat(m.end).replace(tzinfo=UTC) if m.end else datetime.now(UTC)).timestamp())
        hi -= (3 if m.intraday else 60) * 86400
        for _ in range(50):
            t = random.randint(lo, hi)
            d = datetime.fromtimestamp(t, UTC)
            if d.weekday() < 5:
                around = int(d.replace(hour=6, minute=0, second=0).timestamp())
                break
    c = {
        "id": secrets.token_hex(4),
        "title": body.title.strip(),
        "symbol": m.symbol,
        "tf": body.tf,
        "around": around,
        "created_by": user.name,
        "created_at": datetime.now(UTC).isoformat(),
    }
    state.put(CH_KEY, [*_challenges(), c][-50:])
    audit(db, user, "izazov_dodan", {"id": c["id"], "naslov": c["title"], "tržište": c["symbol"]})
    return c


@ch_router.get("/{cid}")
def challenge(cid: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    c = next((x for x in _challenges() if x["id"] == cid), None)
    if c is None:
        raise HTTPException(404, "Nema izazova")
    return {**c, "results": _results(db, cid), "tag": f"izazov:{cid}"}


@ch_router.delete("/{cid}")
def delete_challenge(cid: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.core.security import admin_user

    admin_user(user)
    state.put(CH_KEY, [x for x in _challenges() if x["id"] != cid])
    audit(db, user, "izazov_obrisan", {"id": cid})
    return {"deleted": cid}
