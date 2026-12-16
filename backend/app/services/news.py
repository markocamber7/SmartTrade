"""News ingestion: dedup, classification, relevance, and push decisions."""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models import Instrument, NewsItem, Position, ScanResult, User
from app.services.notifier import notify
from app.services.providers.base import NewsDTO, NewsProvider, ProviderUnavailable
from app.services.providers.news_sources import (
    DemoNewsProvider,
    FinnhubNewsProvider,
    ForexFactoryCalendarProvider,
    RssNewsProvider,
)

BIG_NEWS_PATTERNS = [
    r"\brate decision\b",
    r"\binterest rates?\b",
    r"\bfomc\b",
    r"monetary policy",
    r"\bcpi\b",
    r"\binflation\b",
    r"non-?farm",
    r"\bbankrupt",
    r"\bmerger\b",
    r"\bacquisition\b",
    r"\bguidance\b",
    r"\bdefault\b",
    r"emergency",
    r"\bsanction",
    r"kamatn",
    r"inflacij",
]
NAME_ALIASES = {
    "bitcoin": "BTCUSDT",
    "btc": "BTCUSDT",
    "ethereum": "ETHUSDT",
    "ether": "ETHUSDT",
    "gold": "XAUUSD",
    "zlato": "XAUUSD",
    "s&p 500": "SPY",
    "nasdaq": "QQQ",
    "euro": "EURUSD",
    "sterling": "GBPUSD",
    "pound": "GBPUSD",
    "google": "GOOGL",
    "facebook": "META",
}
STOP = {"the", "a", "an", "of", "to", "in", "on", "for", "and", "or", "is", "at", "by", "with", "from"}


def normalize_title(title: str) -> str:
    t = title.lower()
    t = re.sub(r"\s[-|–]\s[^-|–]+$", "", t)  # drop " - Source" suffix
    t = re.sub(r"[^a-z0-9čćžšđ ]+", " ", t)
    return " ".join(w for w in t.split() if w not in STOP)


def dedup_key(title: str) -> str:
    return hashlib.sha256(normalize_title(title).encode()).hexdigest()[:32]


def jaccard(a: str, b: str) -> float:
    sa, sb = set(normalize_title(a).split()), set(normalize_title(b).split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def classify(item: NewsDTO) -> tuple[str, str]:
    if item.kind in ("CALENDAR", "MARKET", "BIG_NEWS", "CONGRESS", "FILING"):
        return item.kind, item.impact
    text = f"{item.title} {item.summary or ''}".lower()
    if any(re.search(p, text) for p in BIG_NEWS_PATTERNS):
        return "BIG_NEWS", "high"
    return "NEWS", item.impact


def tag_symbols(item: NewsDTO, instruments: list[Instrument]) -> list[str]:
    syms = set(item.symbols)
    text = f" {item.title} {item.summary or ''} ".lower()
    for inst in instruments:
        first_word = inst.name.split()[0].lower().strip(".,")
        if (inst.asset_class in ("stock", "etf") and re.search(rf"\b{re.escape(inst.symbol.lower())}\b", text)) or (
            len(first_word) > 3 and inst.asset_class == "stock" and re.search(rf"\b{re.escape(first_word)}\b", text)
        ):
            syms.add(inst.symbol)
    for alias, sym in NAME_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", text):
            syms.add(sym)
    from app.services.linking import matches, words_for

    for inst in instruments:
        if inst.asset_class != "stock" and matches(text, words_for(inst.symbol, inst.asset_class, inst.name)):
            syms.add(inst.symbol)
    return sorted(syms)


def providers_for(s: Settings, favorites: list[str]) -> list[NewsProvider]:
    if s.data_mode == "demo":
        return [DemoNewsProvider()]
    out: list[NewsProvider] = []
    if s.enable_rss:
        out.append(RssNewsProvider())
    if s.enable_calendar:
        out.append(ForexFactoryCalendarProvider())
    if s.finnhub_api_key:
        out.append(FinnhubNewsProvider(s.finnhub_api_key, [f for f in favorites if f.isalpha()]))
    if not out and s.data_mode == "auto":
        out.append(DemoNewsProvider())
    return out


def ingest(db: Session, items: list[NewsDTO]) -> list[NewsItem]:
    """Store new items; drop exact duplicates (normalized title) and near duplicates (Jaccard ≥ 0.8, 48 h)."""
    instruments = list(db.scalars(select(Instrument)))
    since = datetime.now(UTC) - timedelta(hours=48)
    recent = [n.title for n in db.scalars(select(NewsItem).where(NewsItem.created_at >= since))]
    new: list[NewsItem] = []
    for it in items:
        if not it.title:
            continue
        key = dedup_key(it.title)
        if db.scalar(select(NewsItem.id).where(NewsItem.dedup_key == key)) is not None:
            continue
        if any(jaccard(it.title, t) >= 0.8 for t in recent):
            continue
        kind, impact = classify(it)
        row = NewsItem(
            dedup_key=key,
            kind=kind,
            title=it.title[:500],
            summary=it.summary,
            url=it.url,
            source=it.source,
            symbols=tag_symbols(it, instruments),
            impact=impact,
            published_at=it.published_at,
            is_demo=it.is_demo,
        )
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        recent.append(it.title)
        new.append(row)
    return new


def is_push_relevant(item: NewsItem, favorites: set[str]) -> tuple[bool, str]:
    """Push only for news about favourites and for high-impact macro events."""
    if set(item.symbols) & favorites:
        return True, "favorit"
    if item.impact == "high" and item.kind in ("BIG_NEWS", "CALENDAR") and "MACRO" in item.symbols:
        return True, "makro visokog utjecaja"
    return False, "nije relevantno"


KIND_LABEL = {"BIG_NEWS": "VELIKA VIJEST", "CALENDAR": "KALENDAR", "NEWS": "VIJEST", "MARKET": "TRŽIŠTE"}


VERDICT_HR = {"BUY": "KUPI", "HOLD": "DRŽI", "SELL": "PRODAJ"}


def held_symbols(db: Session, user_id: int) -> set[str]:
    return set(db.scalars(select(Position.symbol).where(Position.user_id == user_id, Position.quantity > 0)))


def invest_view(db: Session, symbol: str) -> str | None:
    """Latest scanner verdict for a stock/ETF in plain words, or None when it was never scanned."""
    r = db.scalar(select(ScanResult).where(ScanResult.symbol == symbol).order_by(ScanResult.created_at.desc()).limit(1))
    if r is None:
        return None
    tech = f"tehnika {r.technical_score:.0f}/100" if r.technical_score is not None else "tehnika —"
    fund = f"fundamenti {r.fundamental_score:.0f}/100" if r.fundamental_score is not None else "fundamenti —"
    demo = " [DEMO cijene]" if r.is_demo else ""
    return f"Ocjena ulaganja: {VERDICT_HR.get(r.verdict, r.verdict)} ({tech}, {fund}){demo}"


def stock_news_text(db: Session, it: NewsItem, symbol: str, held: bool) -> tuple[str, str]:
    """(title, body) for news about one followed element: what happened, what it usually means, the current view."""
    from app.services.news_desk import read_news

    inst = db.get(Instrument, symbol)
    big = it.kind == "BIG_NEWS" or it.impact == "high"
    prefix = "[DEMO] " if it.is_demo else ""
    title = f"{prefix}{symbol} · {'VAŽNA VIJEST' if big else 'vijest'}: {it.title}"[:300]
    _, meaning = read_news(it.title, it.summary or "", inst.asset_class if inst else "stock", symbol)
    lines = [meaning] if meaning else []
    view = invest_view(db, symbol)
    if view:
        lines.append(view + (" · imaš u portfelju" if held else ""))
    elif held:
        lines.append("Imaš u portfelju.")
    lines.append(f"Izvor: {it.source}")
    return title, "\n".join(lines)


def push_news(db: Session, user: User, items: list[NewsItem], favorites: set[str]) -> int:
    sent = 0
    now = datetime.now(UTC)
    held = held_symbols(db, user.id)
    followed = set(favorites) | held
    for it in items:
        ok, why = is_push_relevant(it, followed)
        if not ok:
            continue
        if it.kind == "CALENDAR":
            # calendar events are pushed shortly before they happen (handled by push_upcoming_calendar)
            continue
        if now - _aware(it.published_at) > timedelta(hours=6):
            continue  # stale news is shown in the list but not pushed
        mine = [s for s in it.symbols if s in followed]
        if mine:
            sym = next((s for s in mine if s in held), mine[0])
            title, body = stock_news_text(db, it, sym, sym in held)
        else:
            prefix = "[DEMO] " if it.is_demo else ""
            title, body = f"{prefix}{KIND_LABEL[it.kind]}: {it.title}"[:300], f"{it.source} · {why}"
        res = notify(
            db,
            user,
            category=it.kind,
            title=title,
            body=body,
            url=f"/fundamentalna?s={mine[0]}" if mine else "/obavijesti",
            dedup_key=f"news:{it.dedup_key}",
        )
        sent += res == "sent"
    return sent


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def push_upcoming_calendar(
    db: Session, user: User, favorites: set[str], lead: timedelta = timedelta(minutes=60), tag: str = "cal"
) -> int:
    now = datetime.now(UTC)
    rows = db.scalars(
        select(NewsItem).where(
            NewsItem.kind == "CALENDAR",
            NewsItem.impact == "high",
            NewsItem.published_at >= now - (timedelta(minutes=5) if tag == "cal" else timedelta(0)),
            NewsItem.published_at <= now + lead,
        )
    )
    sent = 0
    for it in rows:
        ok, _ = is_push_relevant(it, favorites)
        if not ok:
            continue
        mins = int((_aware(it.published_at) - now).total_seconds() // 60)
        prefix = "[DEMO] " if it.is_demo else ""
        res = notify(
            db,
            user,
            category="CALENDAR",
            title=f"{prefix}KALENDAR za {max(mins, 0)} min: {it.title}"[:300],
            body=f"{it.summary or ''} · visok utjecaj",
            url="/obavijesti",
            dedup_key=f"{tag}:{it.dedup_key}",
        )
        sent += res == "sent"
    return sent


def refresh_news_and_notify(db: Session) -> dict:
    from app.services.market import favorites_for

    s = get_settings()
    users = list(db.scalars(select(User)))
    all_favs = sorted({f for u in users for f in favorites_for(db, u.id) | held_symbols(db, u.id)})
    status: dict[str, str] = {}
    fetched: list[NewsDTO] = []
    for p in providers_for(s, all_favs):
        try:
            got = p.fetch()
            fetched.extend(got)
            status[p.name] = getattr(p, "status_note", None) or f"ok ({len(got)})"
            for src, st in (getattr(p, "feed_status", None) or {}).items():
                status[f"rss:{src}"] = st
        except ProviderUnavailable as exc:
            status[p.name] = f"nedostupno: {exc}"[:200]
            for src, st in (getattr(p, "feed_status", None) or {}).items():
                status[f"rss:{src}"] = st
    new = ingest(db, fetched)
    pushed = 0
    for u in users:
        favs = favorites_for(db, u.id)
        pushed += push_news(db, u, new, favs) + push_upcoming_calendar(db, u, favs)
    from datetime import UTC, datetime

    from app.core import state

    out = {"sources": status, "new": len(new), "pushed": pushed}
    state.put("news_refresh", {**out, "at": datetime.now(UTC).isoformat()})
    return out


def calendar_reminders(db: Session) -> int:
    """Second reminder 15 minutes before each high-impact event (the first one goes about an hour before)."""
    from app.services.market import favorites_for

    return sum(
        push_upcoming_calendar(db, u, favorites_for(db, u.id), lead=timedelta(minutes=15), tag="cal15")
        for u in db.scalars(select(User))
    )


def upcoming(db: Session, user: User, limit: int = 5, hours: int = 72) -> list[dict]:
    """Next high-impact calendar events, with whether they are pushed to this user."""
    from app.services.market import favorites_for

    now = datetime.now(UTC)
    favs = favorites_for(db, user.id)
    rows = db.scalars(
        select(NewsItem)
        .where(
            NewsItem.kind == "CALENDAR",
            NewsItem.impact == "high",
            NewsItem.published_at >= now - timedelta(minutes=2),
            NewsItem.published_at <= now + timedelta(hours=hours),
        )
        .order_by(NewsItem.published_at)
        .limit(limit)
    ).all()
    return [
        {
            "title": r.title,
            "summary": r.summary,
            "at": _aware(r.published_at).isoformat(),
            "in_min": int((_aware(r.published_at) - now).total_seconds() // 60),
            "pushed": is_push_relevant(r, favs)[0],
            "is_demo": r.is_demo,
        }
        for r in rows
    ]
