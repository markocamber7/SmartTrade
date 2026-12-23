"""Investments scanner: fundamental score + technical score + agreement, explained by Claude from real inputs."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Instrument, NewsItem, ScanResult, User
from app.services.ai import summarize
from app.services.market import get_series
from app.services.notifier import notify
from app.services.providers.base import ProviderUnavailable
from app.services.providers.fundamentals import DemoFundamentals, FinnhubFundamentals, FundamentalsProvider


def fundamentals_provider() -> FundamentalsProvider | None:
    s = get_settings()
    if s.data_mode == "demo":
        return DemoFundamentals()
    if s.finnhub_api_key:
        return FinnhubFundamentals(s.finnhub_api_key)
    # without a key there are no fundamentals: synthetic ones would mark every stock DEMO even with real prices
    return None


def _clip(x: float) -> float:
    return float(max(0.0, min(100.0, x)))


def fundamental_score(m: dict) -> tuple[float | None, list[str]]:
    parts, why = [], []
    if m.get("pe") is not None and m["pe"] > 0:
        pe = float(m["pe"])
        parts.append(_clip(100 - (pe - 10) * 2.5))
        why.append(f"P/E {pe:.1f}")
    if m.get("revenue_growth") is not None:
        g = float(m["revenue_growth"])
        parts.append(_clip(50 + g * 250))
        why.append(f"rast prihoda {g * 100:+.1f} %")
    if m.get("net_margin") is not None:
        nm = float(m["net_margin"])
        parts.append(_clip(nm * 400))
        why.append(f"neto marža {nm * 100:.1f} %")
    if m.get("roe") is not None:
        roe = float(m["roe"])
        parts.append(_clip(roe * 300))
        why.append(f"ROE {roe * 100:.1f} %")
    if m.get("debt_to_equity") is not None:
        de = float(m["debt_to_equity"])
        parts.append(_clip(100 - de * 40))
        why.append(f"dug/kapital {de:.2f}")
    if len(parts) < 3:
        return None, ["nema dovoljno fundamentalnih podataka"]
    return round(float(np.mean(parts)), 1), why


def technical_score(closes: list[float]) -> tuple[float | None, list[str], dict]:
    c = np.asarray(closes, float)
    if len(c) < 210:
        return None, ["nema dovoljno povijesti cijena (treba 210 dana)"], {}
    sma50, sma200 = c[-50:].mean(), c[-200:].mean()
    ret63 = c[-1] / c[-64] - 1
    d = np.diff(c[-15:])
    up, dn = d[d > 0].sum(), -d[d < 0].sum()
    rsi = 100.0 if dn == 0 else 100 - 100 / (1 + up / dn)
    off_high = c[-1] / c[-252:].max() - 1
    score = 50.0
    score += 15 if c[-1] > sma200 else -15
    score += 10 if sma50 > sma200 else -10
    score += _clip(50 + ret63 * 250) / 5 - 10
    score += -5 if rsi > 75 else (5 if rsi < 30 else 0)
    score = _clip(score)
    why = [
        f"cijena {'iznad' if c[-1] > sma200 else 'ispod'} SMA200",
        f"SMA50 {'iznad' if sma50 > sma200 else 'ispod'} SMA200",
        f"povrat 3 mj. {ret63 * 100:+.1f} %",
        f"RSI14 {rsi:.0f}",
        f"{off_high * 100:.1f} % od 52-tjednog maksimuma",
    ]
    facts = {
        "sma200_trend": "gore" if c[-1] > sma200 else "dolje",
        "povrat_3mj_pct": round(ret63 * 100, 1),
        "rsi14": round(float(rsi)),
        "od_52t_max_pct": round(off_high * 100, 1),
    }
    return round(score, 1), why, facts


def verdict(fund: float | None, tech: float | None) -> tuple[str, str]:
    if tech is None:
        return "HOLD", "nema podataka"
    if fund is None:
        agree = "samo tehnika"
        v = "BUY" if tech >= 65 else "SELL" if tech <= 35 else "HOLD"
        return v, agree
    if fund >= 60 and tech >= 60:
        return "BUY", "slažu se (pozitivno)"
    if fund <= 40 and tech <= 40:
        return "SELL", "slažu se (negativno)"
    if (fund >= 60 and tech <= 40) or (fund <= 40 and tech >= 60):
        return "HOLD", "ne slažu se"
    return "HOLD", "neutralno"


# no free daily prices for these listings: the trend comes from a US-listed fund that tracks (almost) the same index
PRICE_PROXY = {"VWCE": ("VT", "VT prati gotovo isti svjetski indeks, u USD")}


def _daily_series(db: Session, inst: Instrument):
    series = get_series(db, inst.symbol, "1d", 400)
    if (series.status != "ok" or len(series.candles) < 210) and inst.symbol in PRICE_PROXY:
        sym, why = PRICE_PROXY[inst.symbol]
        alt = get_series(db, sym, "1d", 400)
        if alt.status == "ok" and alt.candles:
            return replace(alt, source=f"{alt.source} · trend prema {sym}"), f"trend prema {sym} ({why})"
    return series, None


def scan_symbol(db: Session, inst: Instrument, fp: FundamentalsProvider | None) -> dict:
    series, proxy = _daily_series(db, inst)
    closes = [c.close for c in series.candles]
    tech, tech_why, tech_facts = technical_score(closes) if series.status == "ok" else (None, ["nema podataka"], {})
    if proxy and tech is not None:
        tech_why = [proxy, *tech_why]
    fund, fund_why, metrics = None, ["nema podataka"], {}
    sources: list[dict] = []
    fund_demo = False
    if inst.asset_class != "stock":
        from app.services import news_desk

        sc, fund_why = news_desk.class_fundamentals(db, inst)
        fund = None if sc is None else round(_clip(50 + sc * 25), 1)
    if inst.asset_class == "stock":
        if fp is None:
            fund_why = ["nema izvora fundamentalnih podataka (besplatni FINNHUB_API_KEY)"]
        else:
            try:
                metrics = fp.metrics(inst.symbol)
                fund, fund_why = fundamental_score(metrics)
                fund_demo = fp.is_demo
                if fp.source_url(inst.symbol):
                    sources.append({"title": f"{fp.name}: {inst.symbol}", "url": fp.source_url(inst.symbol)})
            except ProviderUnavailable as exc:
                fund_why = [f"izvor nedostupan ({exc})"[:120]]
    v, agree = verdict(fund, tech)
    since = datetime.now(UTC) - timedelta(days=3)
    news = [
        n
        for n in db.scalars(
            select(NewsItem).where(NewsItem.published_at >= since).order_by(NewsItem.published_at.desc()).limit(200)
        )
        if inst.symbol in n.symbols
    ][:3]
    sources += [{"title": f"{n.source}: {n.title[:80]}", "url": n.url} for n in news if n.url]
    is_demo = series.is_demo or fund_demo
    payload = {
        "instrument": f"{inst.symbol} ({inst.name})",
        "facts": {
            "preporuka_modela": v,
            "fundamentalni_rezultat_0_100": fund,
            "tehnicki_rezultat_0_100": tech,
            "poklapanje": agree,
            **{k: (round(val, 4) if isinstance(val, float) else val) for k, val in metrics.items()},
            **tech_facts,
            "vijesti": [n.title for n in news] or None,
        },
        "napomena": "DEMO podaci, nisu stvarni" if is_demo else None,
    }
    ai = summarize(db, "scan", payload)
    return {
        "symbol": inst.symbol,
        "name": inst.name,
        "asset_class": inst.asset_class,
        "verdict": v,
        "fundamental": {"score": fund, "why": fund_why},
        "technical": {"score": tech, "why": tech_why},
        "agreement": agree,
        "summary": ai["text"],
        "summary_source": ai["source"],
        "sources": sources,
        "is_demo": is_demo,
        "price_source": series.source,
    }


EXTRA_FOLLOWED = 15  # stocks/ETFs users follow or hold, on top of SCANNER_SYMBOLS (data sources have rate limits)


def followed_stocks(db: Session) -> list[str]:
    """Stocks and ETFs any user follows or holds, so their kupi/prodaj view exists for notifications."""
    from app.models import Favorite, Position

    syms = set(db.scalars(select(Favorite.symbol))) | set(db.scalars(select(Position.symbol)))
    if not syms:
        return []
    q = select(Instrument).where(Instrument.symbol.in_(syms), Instrument.asset_class.in_(("stock", "etf")))
    rows = db.scalars(q)
    return sorted(i.symbol for i in rows)


def run_scanner(db: Session) -> list[dict]:
    s = get_settings()
    symbols = [x.strip() for x in s.scanner_symbols.split(",") if x.strip()]
    symbols += [x for x in followed_stocks(db) if x not in symbols][:EXTRA_FOLLOWED]
    fp = fundamentals_provider()
    out = []
    for sym in symbols:
        inst = db.get(Instrument, sym)
        if inst is None:
            continue
        r = scan_symbol(db, inst, fp)
        db.add(
            ScanResult(
                symbol=sym,
                verdict=r["verdict"],
                fundamental_score=r["fundamental"]["score"],
                technical_score=r["technical"]["score"],
                agreement=r["agreement"],
                payload=r,
                is_demo=r["is_demo"],
            )
        )
        out.append(r)
    db.commit()
    return out


def latest_results(db: Session) -> list[dict]:
    rows = db.scalars(select(ScanResult).order_by(ScanResult.created_at.desc()).limit(400)).all()
    seen: dict[str, dict] = {}
    for r in rows:
        if r.symbol not in seen:
            seen[r.symbol] = {**r.payload, "scanned_at": r.created_at.isoformat()}
    order = {"BUY": 0, "HOLD": 1, "SELL": 2}
    return sorted(seen.values(), key=lambda x: (order.get(x["verdict"], 3), -(x["technical"]["score"] or 0)))


def _previous_verdicts(db: Session) -> dict[str, str]:
    prev: dict[str, str] = {}
    for r in db.scalars(select(ScanResult).order_by(ScanResult.created_at.desc()).limit(400)):
        prev.setdefault(r.symbol, r.verdict)
    return prev


def run_scanner_and_notify(db: Session) -> dict:
    prev = _previous_verdicts(db)
    results = run_scanner(db)
    users = list(db.scalars(select(User)))
    pushed = 0
    for r in results:
        strong = (
            r["verdict"] == "BUY"
            and (r["technical"]["score"] or 0) >= 70
            and (r["fundamental"]["score"] is None or r["fundamental"]["score"] >= 70)
        )
        if strong and prev.get(r["symbol"]) != "BUY":
            for u in users:
                pre = "[DEMO] " if r["is_demo"] else ""
                res = notify(
                    db,
                    u,
                    "INVEST",
                    f"{pre}Novi jak kandidat: {r['symbol']}",
                    f"Tehnički {r['technical']['score']}, fundamentalno {r['fundamental']['score'] or '—'}",
                    url="/ulaganja",
                    dedup_key=f"invest:{r['symbol']}:{datetime.now(UTC).date()}",
                )
                pushed += res == "sent"
    pushed += push_view_changes(db, users, results, prev)
    return {"scanned": len(results), "pushed": pushed}


def push_view_changes(db: Session, users: list[User], results: list[dict], prev: dict[str, str]) -> int:
    """Kupi / prodaj for what each user follows or holds: a push when the scanner's verdict changes."""
    from app.services.market import favorites_for
    from app.services.news import VERDICT_HR, held_symbols

    changed = {r["symbol"]: r for r in results if prev.get(r["symbol"]) and prev[r["symbol"]] != r["verdict"]}
    if not changed:
        return 0
    pushed = 0
    today = datetime.now(UTC).date()
    for u in users:
        held = held_symbols(db, u.id)
        for sym in sorted((favorites_for(db, u.id) | held) & changed.keys()):
            r = changed[sym]
            new, old = VERDICT_HR.get(r["verdict"], r["verdict"]), VERDICT_HR.get(prev[sym], prev[sym])
            pre = "[DEMO] " if r["is_demo"] else ""
            hint = " · imaš u portfelju" if sym in held else ""
            body = (
                f"Ocjena: {old} → {new}{hint}. Tehnika {r['technical']['score'] or '—'}/100, fundamenti "
                f"{r['fundamental']['score'] or '—'}/100. Ocjena skenera nije dokazana strategija; odluku donosiš ti."
            )
            res = notify(
                db,
                u,
                "INVEST_VIEW",
                f"{pre}{sym}: {new}"[:300],
                body,
                url=f"/fundamentalna?s={sym}",
                dedup_key=f"view:{sym}:{r['verdict']}:{today}",
            )
            pushed += res == "sent"
    return pushed
