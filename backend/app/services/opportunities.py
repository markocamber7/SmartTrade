"""Prilike: daily scan of a wider universe (stocks, ETFs, crypto), including instruments the user does not follow.

Rules (fixed in code, not a model's opinion; all NEPOTVRĐENO):
- stocks / ETFs: technical score ≥ 70 (trend above SMA200/SMA50, 3-month momentum, not overbought) AND, for stocks,
  fundamental score ≥ 60 when a fundamentals source exists, AND the news/fundamentals desk total is not negative;
- crypto: the locked daily-trend rule (rounds 14/19) opened a NEW long in the last 3 days.
Only real (non-demo) prices are ever pushed; demo rows are listed on the screen with a DEMO label and never pushed.
Push: only new opportunities (not pushed for the same symbol in the last 14 days), at most 3 per day, if the user
keeps "obavijesti o prilikama" on. Quiet hours and the hourly limit of the notifier still apply.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import state
from app.models import Instrument, NotificationLog, User
from app.services import news_desk as N
from app.services.market import favorites_for, get_series
from app.services.scanner import fundamental_score, fundamentals_provider, technical_score
from app.services.sizing import investment_allocation

TECH_MIN = 70.0
FUND_MIN = 60.0
PUSH_PER_DAY = 3
REPUSH_DAYS = 14
CRYPTO_NEW_DAYS = 3


def is_opportunity(asset_class: str, tech: float | None, fund: float | None, news_total: float | None) -> bool:
    if asset_class not in ("stock", "etf", "index", "metal"):
        return False
    if tech is None or tech < TECH_MIN:
        return False
    if asset_class == "stock" and fund is not None and fund < FUND_MIN:
        return False
    return news_total is None or news_total >= 0


def score(tech: float | None, fund: float | None, news_total: float | None) -> float:
    """0..100 for ordering: technical and fundamental scores, news total mapped from -2..2 to 0..100."""
    parts = [x for x in (tech, fund, None if news_total is None else 50 + 25 * news_total) if x is not None]
    return round(sum(parts) / len(parts), 1) if parts else 0.0


def _stock_etf(db: Session, user: User, inst: Instrument, fp, macro: dict) -> dict | None:
    series = get_series(db, inst.symbol, "1d", 400, fetch_if_stale=True)
    if series.status != "ok" or len(series.candles) < 210:
        return None
    closes = [c.close for c in series.candles]
    tech, tech_why, _ = technical_score(closes)
    fund: float | None = None
    fund_why: list[str] = []
    fund_demo = False
    if inst.asset_class == "stock" and fp is not None:
        try:
            fund, fund_why = fundamental_score(fp.metrics(inst.symbol))
            fund_demo = fp.is_demo
        except Exception:  # provider unavailable: fundamentals simply missing
            fund, fund_why = None, ["fundamenti: izvor nedostupan"]
    a = N.assess(db, user, inst, macro)
    if not is_opportunity(inst.asset_class, tech, fund, a["total"]):
        return None
    why = [w for w in tech_why if not w.startswith("-")][:3] + fund_why[:2]
    for r in a["reasons"][:2]:
        why.append(f"{r['text']} ({r['source']})")
    return {
        "symbol": inst.symbol,
        "name": inst.name,
        "asset_class": inst.asset_class,
        "kind": {"stock": "trend + fundamenti", "metal": "trend + makro/COT", "index": "trend + makro/COT"}.get(
            inst.asset_class, "trend"
        ),
        "price": closes[-1],
        "score": score(tech, fund, a["total"]),
        "tech": tech,
        "fund": fund,
        "news_total": a["total"],
        "why": why,
        "risks": a["risks"][:3],
        "is_demo": series.is_demo or fund_demo,
        "source": series.source,
        "allocation": investment_allocation(user.account_size, inst.asset_class),
    }


def _crypto(db: Session, user: User) -> list[dict]:
    from app.services import crypto_trend

    out = []
    since = (datetime.now(UTC) - timedelta(days=CRYPTO_NEW_DAYS)).date().isoformat()
    for c in crypto_trend.view(db)["coins"]:
        pos = c.get("position")
        if c.get("status") != "ok" or not pos or pos["direction"] != "long" or pos["since"] < since:
            continue
        out.append(
            {
                "symbol": c["symbol"],
                "name": c["symbol"].removesuffix("USDT"),
                "asset_class": "crypto",
                "kind": "kripto dnevni trend (novi long)",
                "price": c["price"],
                "score": 70.0,
                "tech": None,
                "fund": None,
                "news_total": None,
                "why": [
                    f"Pravilo dnevnog trenda otvorilo long {pos['since']}",
                    f"ulaz ~{pos['entry']:.4g}, početni SL {pos['initial_stop']:.4g}",
                    "Pravilo prošlo test na 2 skupa novih coinova (krugovi 14 i 19)",
                ],
                "risks": [
                    "Kripto: visoka volatilnost i jaka korelacija među coinovima.",
                    "Preporučeni rizik 0,25 % po tradeu.",
                ],
                "is_demo": bool(c.get("is_demo")),
                "source": c.get("source", "binance"),
                "allocation": investment_allocation(user.account_size, "crypto"),
            }
        )
    return out


def scan(db: Session) -> dict:
    users = list(db.scalars(select(User)))
    if not users:
        return {"items": []}
    user = users[0]
    favs = favorites_for(db, user.id)
    macro = N.macro_inputs(fetch=False)
    fp = fundamentals_provider()
    items: list[dict] = []
    for inst in db.scalars(select(Instrument).where(Instrument.asset_class.in_(("stock", "etf", "index", "metal")))):
        r = _stock_etf(db, user, inst, fp, macro)
        if r:
            items.append(r)
    items += _crypto(db, user)
    for it in items:
        it["followed"] = it["symbol"] in favs
    items.sort(key=lambda x: (x["is_demo"], -x["score"]))
    out = {
        "at": datetime.now(UTC).isoformat(),
        "items": items,
        "n_real": sum(1 for i in items if not i["is_demo"]),
        "n_demo": sum(1 for i in items if i["is_demo"]),
    }
    state.put("opportunities", out)
    return out


def record(db: Session, items: list[dict]) -> int:
    """Log each real opportunity once a day (price + SPY) so its 1/5/20-day result vs the index can be measured."""
    from app.models import NewsRecommendation

    day0 = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    bench = get_series(db, "SPY", "1d", 5)
    bench_p = bench.candles[-1].close if bench.candles and not bench.is_demo else None
    n = 0
    for it in items:
        if it["is_demo"] or not it.get("price"):
            continue
        seen = db.scalar(
            select(func.count())
            .select_from(NewsRecommendation)
            .where(
                NewsRecommendation.symbol == it["symbol"],
                NewsRecommendation.rec == "PRILIKA",
                NewsRecommendation.created_at >= day0,
            )
        )
        if seen:
            continue
        db.add(
            NewsRecommendation(
                symbol=it["symbol"],
                rec="PRILIKA",
                score=it["score"],
                confidence="—",
                components={"kind": it["kind"]},
                price=it["price"],
                bench_price=bench_p,
                is_demo=False,
                outcomes={},
            )
        )
        n += 1
    db.commit()
    return n


def run(db: Session) -> dict:
    """Worker job: scan, then push new real opportunities (max 3/day)."""
    from app.services.notifier import notify

    res = scan(db)
    record(db, res["items"])
    users = list(db.scalars(select(User)))
    pushed = 0
    day0 = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    for u in users:
        if not u.notify_opportunities:
            continue
        sent_today = (
            db.scalar(
                select(func.count())
                .select_from(NotificationLog)
                .where(
                    NotificationLog.user_id == u.id,
                    NotificationLog.category == "OPPORTUNITY",
                    NotificationLog.created_at >= day0,
                    NotificationLog.status == "sent",
                )
            )
            or 0
        )
        for it in res["items"]:
            if it["is_demo"] or sent_today >= PUSH_PER_DAY:
                continue
            recent = (
                db.scalar(
                    select(func.count())
                    .select_from(NotificationLog)
                    .where(
                        NotificationLog.user_id == u.id,
                        NotificationLog.category == "OPPORTUNITY",
                        NotificationLog.title.like(f"%{it['symbol']}%"),
                        NotificationLog.created_at >= datetime.now(UTC) - timedelta(days=REPUSH_DAYS),
                    )
                )
                or 0
            )
            if recent:
                continue
            tag = "pratiš" if it["followed"] else "ne pratiš"
            status = notify(
                db,
                u,
                "OPPORTUNITY",
                f"Prilika: {it['symbol']} ({it['kind']})",
                f"{it['name']} · ocjena {it['score']:.0f}/100 · {tag}. "
                f"{it['why'][0] if it['why'] else ''} NEPOTVRĐENO.",
                url=f"/trzista/{it['symbol']}",
                dedup_key=f"opp:{it['symbol']}:{day0.date()}",
            )
            if status == "sent":
                sent_today += 1
                pushed += 1
    return {"found": len(res["items"]), "real": res["n_real"], "pushed": pushed}


def latest() -> dict:
    return state.get("opportunities") or {"at": None, "items": [], "n_real": 0, "n_demo": 0}
