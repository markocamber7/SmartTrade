"""Trading Bot screen, the strategy catalogue and the unified signal feed (Signali).
Read-only toward the market: signals, paper results and the user's own journal records, never orders."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.models import StrategyChange, User

router = APIRouter(prefix="/api")

IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
VIDEO_TYPES = {"video/mp4", "video/webm", "video/quicktime"}
MAX_IMAGE, MAX_VIDEO, MAX_FILES = 10_000_000, 200_000_000, 6


@router.get("/bots")
def bots(_: User = Depends(current_user)) -> dict:
    from app.services.bots import overview

    return overview()


@router.get("/bots/{key}")
def bot(key: str, _: User = Depends(current_user)) -> dict:
    from app.services.bots import overview

    for b in overview()["bots"]:
        if b["key"] == key:
            return b
    raise HTTPException(404, "Nepoznat bot")


FEED_MAX_DAYS = 3650  # "sve": the whole stored history
FEED_MAX_ITEMS = 3000


@router.get("/signals/feed")
def feed(
    days: int = 7, strategy: str | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """Every strategy's signals in one list: SimpleICT, ICT models, own strategies and the paper bots.

    `days` 0 = everything stored; `strategy` (a catalogue key) loads that one strategy's whole period."""
    from app.services.notifier import SIGNAL_SOURCES, source_enabled
    from app.services.strategy_hub import catalogue, collect, first_signal

    days = FEED_MAX_DAYS if days <= 0 else max(1, min(days, FEED_MAX_DAYS))
    since = datetime.now(UTC) - timedelta(days=days)
    cat = catalogue(db, user)
    key = strategy if strategy and any(x["key"] == strategy for x in cat) else None
    items = collect(db, user, since, cat, strategy=key)
    first = first_signal(db, user, key)
    return {
        "items": items[:FEED_MAX_ITEMS],
        "total": len(items),
        "days": days,
        "strategy": key,
        "strategies": [{"key": x["key"], "name": x["name"], "group": x["group"]} for x in cat],
        "first_signal": first.replace(tzinfo=first.tzinfo or UTC).isoformat() if first else None,
        "enabled": {k: source_enabled(user, k) for k in SIGNAL_SOURCES},
        "disclaimer": "Informativno, nije financijski savjet. Samo signali; aplikacija ne izvršava naloge.",
    }


@router.get("/signals/sent")
def signals_sent(
    days: int = 90, limit: int = 200, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """Pregled → Povijest signala: strategies you receive (push on) or run in your Trading Bot."""
    from app.services.journal import decisions_for
    from app.services.notifier import source_enabled
    from app.services.strategy_hub import catalogue, collect, in_bot

    cat = catalogue(db, user)
    keys = {
        c["key"]
        for c in cat
        if in_bot(user, c) or (c["active"] if c["kind"] == "user" else source_enabled(user, c["push_key"]))
    }
    since = datetime.now(UTC) - timedelta(days=max(1, min(days, 365)))
    items = [x for x in collect(db, user, since, cat) if x["strategy"] in keys][: max(1, min(limit, 500))]
    dec = decisions_for(db, user, [x["signal_id"] for x in items if x.get("signal_id")])
    for x in items:
        x["decision"] = dec.get(x.get("signal_id"))
        x["mine"] = x["strategy"].startswith("USER:")
        x["in_bot"] = any(c["key"] == x["strategy"] and in_bot(user, c) for c in cat)
    names = [c["name"] for c in cat if c["key"] in keys]
    return {"items": items, "strategies": names, "days": days}


@router.get("/signals/report")
def signals_report(period: str = "dan", user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services.strategy_hub import report

    try:
        return report(db, user, period)
    except ValueError as exc:
        raise HTTPException(400, "Razdoblje: dan, tjedan, mjesec ili godina") from exc


@router.get("/signals/smt")
def signal_smt(
    symbol: str, side: str, time: int, tf: str = "15m", _: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """SMT check for one signal against its correlated market (real candles only)."""
    from app.services.smt import check

    if side not in ("long", "short"):
        raise HTTPException(400, "smjer: long ili short")
    return check(db, symbol, side, time, tf)


@router.get("/signals/bias")
def signal_bias(
    symbol: str, side: str, time: int | None = None, _: User = Depends(current_user), db: Session = Depends(get_db)
) -> dict:
    """W/D/H4/H1 bias at the signal time: FVG entered, liquidity swept, premium/discount."""
    from app.models import Instrument
    from app.services.bias_context import context
    from app.services.providers.registry import choose_provider

    if side not in ("long", "short"):
        raise HTTPException(400, "smjer: long ili short")
    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise HTTPException(404, "Nepoznat instrument")
    out = context(db, inst.symbol, side, time)
    prov = choose_provider(inst.symbol, inst.asset_class).provider
    out["is_demo"] = bool(prov is None or prov.is_demo)
    return out


@router.get("/signals/now/{symbol}")
def element_now(symbol: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Current W/D/H4/H1 bias of one element and whether an SMT is forming with any correlated market."""
    from app.models import Instrument
    from app.services.bias_context import context, tf_score
    from app.services.bias_context import overall as bias_overall
    from app.services.providers.registry import choose_provider
    from app.services.smt import now_scan

    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise HTTPException(404, "Nepoznat instrument")
    ctx = context(db, inst.symbol, "long", None)
    overall, up, down, known = bias_overall(ctx["rows"])
    for r in ctx["rows"]:
        r["score"] = tf_score(r)
    notes = [x for r in ctx["rows"] for x in r["notes"] if x["kind"] in ("fvg", "sweep") and x["dir"] == overall]
    prov = choose_provider(inst.symbol, inst.asset_class).provider
    return {
        "symbol": inst.symbol,
        "rows": ctx["rows"],
        "overall": overall,
        "up": up,
        "down": down,
        "known": known,
        "headline": notes[0]["text"] if notes else None,
        "smt": now_scan(db, inst.symbol),
        "is_demo": bool(prov is None or prov.is_demo),
        "note": "Opis stanja sada (zatvorene svijeće). Kao filtar nije zasebno testirano.",
    }


@router.get("/signals/entry/{symbol}")
def element_entry(symbol: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Entry on H1 → M30 → M15 → M5 → M1: which of CISD, iFVG, CHoCH, BOS formed, and the first one with the bias."""
    from app.models import Instrument
    from app.services.bias_context import context
    from app.services.bias_context import overall as bias_overall
    from app.services.entry_scan import scan
    from app.services.providers.registry import choose_provider

    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise HTTPException(404, "Nepoznat instrument")
    bias = bias_overall(context(db, inst.symbol, "long", None)["rows"])[0]
    out = scan(db, inst.symbol, bias)
    prov = choose_provider(inst.symbol, inst.asset_class).provider
    out["is_demo"] = bool(prov is None or prov.is_demo)
    return out


class TakeIn(BaseModel):
    item_id: str = Field(max_length=200)
    taken: bool
    source: str | None = None
    source_name: str | None = None
    symbol: str | None = None
    side: str | None = Field(default=None, pattern="^(long|short)$")
    entry: float | None = None
    sl: float | None = None
    tp: float | None = None
    risk_pct: float | None = Field(default=None, gt=0, le=5)


@router.post("/signals/take")
def take(body: TakeIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """I took this signal (→ Portfelj i dnevnik) or I skipped it. A record only; the app places no orders."""
    from app.services import strategy_hub as H

    if body.taken and (body.symbol is None or body.side is None or body.entry is None or body.sl is None):
        raise HTTPException(400, "Za uzeti trejd trebaju tržište, smjer, ulaz i stop loss")
    try:
        return H.take(db, user, body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


# ---------- strategy catalogue (Trading Bot, Odaberi strategije) ----------


@router.get("/strategy-hub")
def hub(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.services.strategy_hub import hub as build

    return build(db, user)


class HubIn(BaseModel):
    mode: str | None = Field(default=None, pattern="^(paper|signal)$")
    in_bot: bool | None = None
    push: bool | None = None
    smt: bool | None = None
    current: bool | None = None


@router.put("/strategy-hub/{key}")
def hub_set(key: str, body: HubIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    from app.models import UserStrategy
    from app.services import strategy_hub as H

    cat = H.catalogue(db, user)
    item = next((x for x in cat if x["key"] == key), None)
    if item is None:
        raise HTTPException(404, "Nepoznata strategija")
    H.set_prefs(db, user, cat, key, body.mode, body.in_bot, body.smt, body.current)
    if body.push is not None:
        if item["kind"] == "user":
            st = db.get(UserStrategy, item["user_strategy_id"])
            if st is not None and st.user_id == user.id:
                st.status = "active" if body.push else "paused"
                if body.push and st.activated_at is None:
                    st.activated_at = datetime.now(UTC)
        else:
            user.signal_sources = {**(user.signal_sources or {}), item["push_key"]: body.push}
        db.commit()
    return next(x for x in H.hub(db, user)["items"] if x["key"] == key)


def _change_dir(cid: int) -> Path:
    from app.services.forward import out_dir

    d = out_dir() / "strategy_changes" / str(cid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _change_view(c: StrategyChange) -> dict:
    return {
        "id": c.id,
        "strategy_key": c.strategy_key,
        "text": c.text,
        "files": c.files or [],
        "status": c.status,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


@router.get("/strategy-hub/{key}/changes")
def changes(key: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(
        select(StrategyChange)
        .where(StrategyChange.user_id == user.id, StrategyChange.strategy_key == key)
        .order_by(StrategyChange.id.desc())
    ).all()
    return {"items": [_change_view(c) for c in rows]}


@router.post("/strategy-hub/{key}/changes")
async def add_change(
    key: str,
    text: str = Form(default=""),
    files: list[UploadFile] = File(default=[]),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """A requested change (text, images, videos). It is stored for a new backtest round; rules are not changed
    automatically, because the success criteria must be written down before anything is computed."""
    from app.services import strategy_hub as H

    if key not in {x["key"] for x in H.catalogue(db, user)}:
        raise HTTPException(404, "Nepoznata strategija")
    if not text.strip() and not files:
        raise HTTPException(400, "Opiši izmjenu ili dodaj sliku / video")
    if len(files) > MAX_FILES:
        raise HTTPException(400, f"Najviše {MAX_FILES} datoteka")
    c = StrategyChange(user_id=user.id, strategy_key=key, text=text.strip()[:5000], files=[])
    db.add(c)
    db.flush()
    saved = []
    d = _change_dir(c.id)
    for i, f in enumerate(files):
        ct = f.content_type or ""
        if ct not in IMAGE_TYPES | VIDEO_TYPES:
            db.rollback()
            raise HTTPException(400, "Podržano: PNG, JPG, WEBP, GIF, MP4, WEBM, MOV")
        limit = MAX_IMAGE if ct in IMAGE_TYPES else MAX_VIDEO
        name = f"{i + 1}_{re.sub(r'[^A-Za-z0-9._-]', '_', f.filename or 'datoteka')[-80:]}"
        size = 0
        with open(d / name, "wb") as out:
            while chunk := await f.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    out.close()
                    (d / name).unlink(missing_ok=True)
                    db.rollback()
                    raise HTTPException(400, f"{f.filename}: prevelika datoteka (najviše {limit // 1_000_000} MB)")
                out.write(chunk)
        saved.append({"name": name, "type": ct, "size": size})
    c.files = saved
    db.commit()
    return _change_view(c)


@router.get("/strategy-hub/changes/{cid}/files/{name}")
def change_file(cid: int, name: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(StrategyChange, cid)
    if c is None or c.user_id != user.id:
        raise HTTPException(404)
    f = next((x for x in c.files or [] if x["name"] == name), None)
    if f is None:
        raise HTTPException(404)
    return FileResponse(_change_dir(cid) / f["name"], media_type=f["type"])
