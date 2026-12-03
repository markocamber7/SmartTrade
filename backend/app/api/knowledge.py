"""Baza znanja API: sources, documents (pasted transcripts / notes / uploaded .srt), dictionary, ideas, report."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db, session_factory
from app.core.security import current_user
from app.models import KnowledgeDoc, KnowledgeSource, StrategyIdea, User
from app.services import backtest_lab as BL
from app.services import knowledge as K

router = APIRouter(prefix="/api/knowledge")


@router.get("")
def overview(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return K.overview(db)


@router.get("/dictionary")
def dictionary(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    K.ensure_seed(db)
    return {"concepts": K.dictionary(db)}


class SourceIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    platform: str = Field(pattern="^(youtube|x|other)$")
    url: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=500)


@router.post("/sources")
def add_source(body: SourceIn, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if db.scalar(select(KnowledgeSource).where(KnowledgeSource.name == body.name)):
        raise HTTPException(409, "Izvor s tim imenom već postoji.")
    url = body.url or K.search_url(body.name, body.platform)
    if not url.startswith(("https://", "http://")):
        raise HTTPException(400, "Link mora počinjati s https://")
    s = KnowledgeSource(name=body.name, platform=body.platform, url=url, note=body.note)
    db.add(s)
    db.commit()
    return {"id": s.id}


@router.put("/sources/{sid}")
def toggle_source(sid: int, active: bool, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    s = db.get(KnowledgeSource, sid)
    if not s:
        raise HTTPException(404)
    s.active = active
    db.commit()
    return {"ok": True}


class DocIn(BaseModel):
    title: str = Field(default="", max_length=300)
    text: str = Field(default="", max_length=400_000)
    kind: str = Field(default="transcript", pattern="^(transcript|post|note)$")
    url: str | None = Field(default=None, max_length=500)
    source_id: int | None = None


def _author(db: Session, source_id: int | None) -> str | None:
    s = db.get(KnowledgeSource, source_id) if source_id else None
    return s.name if s else "ja (bilješka)"


@router.post("/docs")
def add_doc(body: DocIn, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Pasted transcript / X post / note. For a YouTube link the public title + description are added via the
    official API (if YOUTUBE_API_KEY is set); the transcript itself must be pasted (YouTube: ⋯ → Prikaži transkript)."""
    title, text, author = body.title.strip(), body.text.strip(), _author(db, body.source_id)
    meta = K.youtube_meta(body.url) if body.url else None
    if meta:
        title = title or meta["title"]
        text = (text + "\n\n[Opis videa]\n" + meta["description"]).strip()
        author = author if body.source_id else (meta["channel"] or author)
    if len(text) < 20:
        raise HTTPException(
            400,
            "Zalijepi tekst: transkript videa (YouTube: ⋯ ispod videa → Prikaži transkript → kopiraj), tekst objave "
            "s X-a ili svoje bilješke. Za analizu s grafom učitaj sliku (screenshot).",
        )
    return K.add_doc(
        db,
        title=title or body.url or "bilješka",
        text=text,
        kind=body.kind,
        url=body.url,
        source_id=body.source_id,
        author=author,
    )


@router.post("/image")
async def add_image(
    file: UploadFile = File(...),
    note: str = Form(default=""),
    url: str | None = Form(default=None),
    source_id: int | None = Form(default=None),
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Screenshot of a chart analysis (e.g. from X). Read by Claude (vision) if ANTHROPIC_API_KEY is set."""
    from app.core.config import get_settings

    if not get_settings().anthropic_api_key:
        raise HTTPException(
            400, "Za čitanje slike treba ANTHROPIC_API_KEY u .env. Bez njega zalijepi tekst analize ili opiši sliku."
        )
    mt = file.content_type or ""
    if mt not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
        raise HTTPException(400, "Podržano: PNG, JPG, WEBP, GIF.")
    data = await file.read()
    if len(data) > 5_000_000:
        raise HTTPException(400, "Slika je veća od 5 MB.")
    return K.add_doc(
        db,
        title=(note[:80] or file.filename or "analiza sa slike"),
        text=note,
        kind="post",
        url=url or None,
        source_id=source_id,
        author=_author(db, source_id),
        image=(data, mt),
    )


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    source_id: int | None = Form(default=None),
    url: str | None = Form(default=None),
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    name = file.filename or "transkript.txt"
    if not name.lower().endswith((".txt", ".srt", ".vtt", ".md")):
        raise HTTPException(400, "Podržano: .txt, .srt, .vtt, .md")
    raw = (await file.read())[:2_000_000].decode("utf-8", errors="replace")
    text = K.parse_upload(name, raw)
    if len(text.strip()) < 20:
        raise HTTPException(400, "Datoteka je prazna.")
    return K.add_doc(
        db,
        title=name.rsplit(".", 1)[0],
        text=text,
        kind="transcript",
        url=url or None,
        source_id=source_id,
        author=_author(db, source_id),
    )


@router.get("/docs/{did}")
def get_doc(did: int, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    d = db.get(KnowledgeDoc, did)
    if not d:
        raise HTTPException(404)
    return {
        "id": d.id,
        "title": d.title,
        "author": d.author,
        "url": d.url,
        "kind": d.kind,
        "text": d.text[:20000],
        "concepts": d.concepts,
        "missing_blocks": K.missing_blocks(d.concepts or []),
    }


@router.delete("/docs/{did}")
def delete_doc(did: int, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    d = db.get(KnowledgeDoc, did)
    if d:
        db.delete(d)
        db.commit()
    return {"ok": True}


def _process_in_thread(job: str) -> dict:
    with session_factory()() as db:
        return K.process_queue(db, max_ideas=20)


@router.post("/run")
def run_now(_: User = Depends(current_user)) -> dict:
    """Backtest queued ideas now (background thread; the hourly worker job does the same)."""
    return {"job": BL.start("knowledge", _process_in_thread)}


@router.get("/run/{job}")
def run_status(job: str, _: User = Depends(current_user)) -> dict:
    return BL.job_status(job)


@router.post("/report")
def report_now(_: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return K.morning_report(db, notify_users=False)


@router.post("/ideas/{iid}/retest")
def retest(iid: int, _: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    i = db.get(StrategyIdea, iid)
    if not i:
        raise HTTPException(404)
    i.status, i.results = "queued", {}
    db.commit()
    return {"ok": True}


class AutomateIn(BaseModel):
    config_id: str


@router.post("/ideas/{iid}/automate")
def automate(iid: int, body: AutomateIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Make a variant the active signal strategy. Only variants that passed the filter; signals only, never orders."""
    i = db.get(StrategyIdea, iid)
    if not i:
        raise HTTPException(404)
    if body.config_id not in (i.results or {}).get("passed_variants", []):
        raise HTTPException(
            400,
            "Ova varijanta nije prošla kriterije (n ≥ 30 i Ø R > 0 u svakoj ćeliji + BH-FDR). Automatizacija bi "
            "značila signale bez dokaza, pa nije dopuštena.",
        )
    v = next(x for x in i.results["variants"] if x["config_id"] == body.config_id)
    from app.models import UserStrategy
    from app.services.user_signals import MAX_ACTIVE

    n_act = (
        db.scalar(
            select(func.count())
            .select_from(UserStrategy)
            .where(UserStrategy.user_id == user.id, UserStrategy.status == "active")
        )
        or 0
    )
    if n_act >= MAX_ACTIVE:
        raise HTTPException(400, f"Najviše {MAX_ACTIVE} aktivnih strategija po korisniku")
    st = UserStrategy(
        user_id=user.id,
        name=f"Baza znanja: {i.title}"[:120],
        family=i.family,
        params=v["params"],
        ui_params=v["params"],
        symbols=["EURUSD", "GBPUSD"],
        market="fx",
        tf=str(v["params"].get("tf", "M5")),
        backtest={"status": "knowledge", "lab": {"n": v["n"], "mean_r": v["mean_r"], "win": v["win"]}},
        status="active",
        source="knowledge",
        activated_at=datetime.now(UTC),
    )
    db.add(st)
    db.commit()
    return {
        "id": st.id,
        "name": st.name,
        "family": st.family,
        "params": st.params,
        "status": st.status,
        "stats": {"n": v["n"], "mean_r": v["mean_r"], "win": v["win"], "validated": False},
    }
