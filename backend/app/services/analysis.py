"""Instrument analysis for the Tržišta screen and the Signal Desk.

Everything here is deterministic code over stored candles, news and scan results:
- bias per timeframe (W, D, H4, H1): where the last close sits in the previous candle's range → direction toward
  the previous candle's high (above the middle) or low (below the middle) = nearest liquidity on that timeframe;
- liquidity levels: PDH/PDL (previous day), PWH/PWL (previous week);
- newest unfilled H4 fair value gap;
- risk of a position: deterministic sizing (app.services.sizing) for the live signal, or an orientation stop of
  1.5 × ATR(14, H1) when there is no signal (clearly labelled);
- fundamentals: only from real stored scan results / sources; otherwise "nema podataka".
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Instrument, NewsItem, ScanResult, TradeSignal, User
from app.services import sizing as SZ
from app.services.market import get_series, instrument_view
from app.services.providers.base import CandleDTO

TF_API = {"H1": "1h", "H4": "4h", "D": "1d"}
ENTRY_TF = {"W": "M15", "D": "M5", "H4": "M15", "H1": "M5"}  # Marko's narrative → entry mapping
CURRENCY_WORDS = {
    "EUR": ["eur", "euro", "ecb", "lagarde", "eurozone", "europ"],
    "USD": ["usd", "dollar", "fed", "fomc", "powell", "u.s.", "us ", "america"],
    "GBP": ["gbp", "pound", "sterling", "boe", "bank of england", "uk "],
    "JPY": ["jpy", "yen", "boj"],
    "XAU": ["gold", "zlato", "xau"],
}


def weekly(candles: list[CandleDTO]) -> list[CandleDTO]:
    out: list[CandleDTO] = []
    cur = None
    for c in candles:
        wk = c.ts.isocalendar()[:2]
        if cur is None or wk != cur[0]:
            if cur is not None:
                out.append(cur[1])
            cur = (wk, CandleDTO(c.ts, c.open, c.high, c.low, c.close, c.volume))
        else:
            b = cur[1]
            cur = (
                wk,
                CandleDTO(
                    b.ts, b.open, max(b.high, c.high), min(b.low, c.low), c.close, (b.volume or 0) + (c.volume or 0)
                ),
            )
    if cur is not None:
        out.append(cur[1])
    return out


def tf_bias(candles: list[CandleDTO]) -> dict | None:
    """Direction toward the previous candle's liquidity (high if close is above its middle, low otherwise)."""
    if len(candles) < 2:
        return None
    prev, last = candles[-2], candles[-1]
    mid = (prev.high + prev.low) / 2
    d = 1 if last.close >= mid else -1
    return {"dir": d, "target": prev.high if d > 0 else prev.low, "close": last.close}


def liquidity_levels(daily: list[CandleDTO]) -> dict:
    lv: dict = {}
    if len(daily) >= 2:
        lv["PDH"], lv["PDL"] = daily[-2].high, daily[-2].low
    wk = weekly(daily)
    if len(wk) >= 2:
        lv["PWH"], lv["PWL"] = wk[-2].high, wk[-2].low
    return lv


def latest_fvg(candles: list[CandleDTO]) -> dict | None:
    """Newest three-candle gap that later price has not closed through."""
    n = len(candles)
    for k in range(n - 1, 1, -1):
        a, c = candles[k - 2], candles[k]
        if c.low > a.high:
            bottom, top, d = a.high, c.low, 1
        elif c.high < a.low:
            bottom, top, d = c.high, a.low, -1
        else:
            continue
        later = candles[k + 1 :]
        filled = any((x.close < bottom) if d > 0 else (x.close > top) for x in later)
        if not filled:
            return {"dir": d, "bottom": bottom, "top": top, "time": int(candles[k - 1].ts.timestamp())}
    return None


def atr(candles: list[CandleDTO], n: int = 14) -> float | None:
    if len(candles) < n + 1:
        return None
    tr = [
        max(c.high - c.low, abs(c.high - p.close), abs(c.low - p.close))
        for p, c in zip(candles[:-1], candles[1:], strict=True)
    ]
    return float(np.mean(tr[-n:]))


def _fundamentals(db: Session, inst: Instrument) -> dict:
    row = db.scalars(
        select(ScanResult).where(ScanResult.symbol == inst.symbol).order_by(ScanResult.created_at.desc()).limit(1)
    ).first()
    if row is not None and row.fundamental_score is not None:
        s = float(row.fundamental_score)
        score = int(np.clip(round((s - 50) / 20), -2, 2))
        why = (row.payload.get("fundamental") or {}).get("why") or []
        return {
            "score": score,
            "raw": round(s, 1),
            "items": [{"label": w, "value": ""} for w in why],
            "sources": [row.payload.get("fund_source") or ("DEMO" if row.is_demo else "fundamenti")],
            "is_demo": bool(row.is_demo),
            "status": "ok",
        }
    from app.services import cot as COT
    from app.services import crypto_fund
    from app.services import news_desk as N

    items: list[dict] = []
    vals: list[float] = []
    srcs: list[str] = []
    ms, mwhy = N.macro_score(inst.asset_class, inst.symbol, N.macro_inputs(fetch=False))
    if ms is not None:
        vals.append(ms)
        items += [{"label": w, "value": ""} for w in mwhy]
        srcs.append("FRED")
    cs, cwhy = COT.for_symbol(inst.symbol)
    if cs is not None:
        vals.append(cs)
        items += [{"label": w, "value": ""} for w in cwhy]
        srcs.append("CFTC COT")
    if inst.asset_class == "crypto":
        ks, kwhy = crypto_fund.for_symbol(inst.symbol)
        if ks is not None:
            vals.append(ks)
            items += [{"label": w, "value": ""} for w in kwhy]
            srcs.append("CoinGecko")
    if vals:
        return {
            "score": int(np.clip(round(sum(vals) / len(vals)), -2, 2)),
            "items": items,
            "sources": srcs,
            "is_demo": False,
            "status": "ok",
        }
    need = {
        "fx": "FRED makro i COT još nisu pročitani (radnik ih osvježava)",
        "metal": "FRED (realni prinosi, dolar) i COT još nisu pročitani",
        "crypto": "CoinGecko i COT još nisu pročitani",
        "etf": "TER i vrednovanje: izvor nije spojen; makro još nije pročitan",
        "index": "FRED makro i COT još nisu pročitani",
        "stock": "fundamenti: dodaj FINNHUB_API_KEY ili SEC_USER_AGENT",
    }.get(inst.asset_class, "nema rezultata skenera")
    return {"score": None, "items": [], "sources": [], "is_demo": False, "status": "no_data", "message": need}


def _news(db: Session, inst: Instrument, limit: int = 8) -> list[dict]:
    from app.services.linking import is_linked

    rows = db.scalars(select(NewsItem).order_by(NewsItem.published_at.desc()).limit(500)).all()
    out = []
    from app.services.news_desk import explain as _explain  # local: news_desk imports this module

    for n in rows:
        text = f"{n.title} {n.summary or ''}"
        if not is_linked(n.symbols, n.kind, n.impact, text, inst.symbol, inst.asset_class, inst.name):
            continue
        base = inst.symbol[:3]
        stance = "neutralno"
        if inst.asset_class == "fx" and n.kind != "CALENDAR":
            stance = "neutralno"
        out.append(
            {
                "time": n.published_at.isoformat(),
                "title": n.title,
                "source": n.source,
                "url": n.url,
                "kind": n.kind,
                "impact": n.impact,
                "stance": stance,
                "base": base,
                "meaning": _explain(n.title, n.summary or "", inst.asset_class, inst.symbol),
            }
        )
        if len(out) >= limit:
            break
    return out


def _upcoming_high_impact(db: Session, hours: int = 24) -> NewsItem | None:
    now = datetime.now(UTC)
    return db.scalars(
        select(NewsItem)
        .where(NewsItem.kind == "CALENDAR", NewsItem.impact == "high", NewsItem.published_at >= now)
        .where(NewsItem.published_at <= now + timedelta(hours=hours))
        .order_by(NewsItem.published_at)
        .limit(1)
    ).first()


def _live_signal(db: Session, symbol: str) -> TradeSignal | None:
    since = datetime.now(UTC) - timedelta(days=2)
    return db.scalars(
        select(TradeSignal)
        .where(TradeSignal.symbol == symbol, TradeSignal.created_at >= since, TradeSignal.user_id.is_(None))
        .where(TradeSignal.phase.in_(("order_ready", "filled", "trigger")))
        .order_by(TradeSignal.created_at.desc())
        .limit(1)
    ).first()


def risk_today(db: Session) -> dict:
    """Risk the user actually took (trades entered in Portfelj i dnevnik), not strategy signals."""
    from app.models import ExecutedTrade

    now = datetime.now(UTC)
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week0 = day0 - timedelta(days=day0.weekday())
    week = db.scalars(select(ExecutedTrade).where(ExecutedTrade.opened_at >= week0)).all()

    def aware(t: datetime) -> datetime:
        return t if t.tzinfo else t.replace(tzinfo=UTC)

    used_w = sum(t.risk_pct / 100 for t in week)
    used_d = sum(t.risk_pct / 100 for t in week if aware(t.opened_at) >= day0)
    closed = db.scalars(
        select(ExecutedTrade).where(ExecutedTrade.r.is_not(None)).order_by(ExecutedTrade.closed_at)
    ).all()
    cons = SZ.consecutive_losses([float(t.r) for t in closed if t.r is not None])
    return SZ.daily_guard(used_d, used_w, cons).to_dict()


def series_for(db: Session, symbol: str) -> dict[str, list[CandleDTO]]:
    out: dict[str, list[CandleDTO]] = {}
    for tf, api_tf in TF_API.items():
        res = get_series(db, symbol, api_tf, 300 if tf != "D" else 400)
        out[tf] = res.candles if res.status == "ok" else []
    out["W"] = weekly(out["D"])
    return out


def analyse(db: Session, user: User, symbol: str) -> dict:
    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise KeyError(symbol)
    view = instrument_view(db, inst, set(), None)
    ser = series_for(db, inst.symbol)
    price = view["price"]
    bias: dict[str, dict | None] = {}
    for tf in ("W", "D", "H4", "H1"):
        b = tf_bias(ser[tf])
        bias[tf] = b
    dirs = [b["dir"] for b in bias.values() if b]
    htf = [b["dir"] for t in ("W", "D") if (b := bias.get(t))]
    htf_dir = int(np.sign(sum(htf))) if htf else 0
    levels = liquidity_levels(ser["D"])
    fvg_h4 = latest_fvg(ser["H4"][-120:]) if ser["H4"] else None
    narrative_tf = "H4" if fvg_h4 else "H1"
    entry_tf = ENTRY_TF[narrative_tf]
    fund = _fundamentals(db, inst)
    news = _news(db, inst)
    event = _upcoming_high_impact(db)

    # --- position: live signal or orientation stop
    sig = _live_signal(db, inst.symbol)
    a = atr(ser["H1"])
    setup: dict | None = None
    if sig and sig.entry and sig.stop:
        d = 1 if sig.direction == "long" else -1
        setup = {"source": "signal", "dir": d, "entry": sig.entry, "stop": sig.stop, "target": sig.target}
    elif price and a and dirs:
        d = htf_dir or dirs[-1]
        stop = price - d * 1.5 * a
        risk = abs(price - stop)
        cands = [levels.get(k) for k in (("PDH", "PWH") if d > 0 else ("PDL", "PWL"))]
        ok = sorted((x for x in cands if x is not None and (x - price) * d >= risk), key=lambda x: abs(x - price))
        tgt = ok[0] if ok else None
        setup = {"source": "orientation", "dir": d, "entry": price, "stop": stop, "target": tgt}

    h1b = bias.get("H1")
    h1_against = bool(h1b and htf_dir and h1b["dir"] != htf_dir)
    against_htf = bool(setup and htf_dir and setup["dir"] != htf_dir) or h1_against
    against_fund = bool(setup and fund["score"] is not None and fund["score"] * setup["dir"] < 0)
    rf = SZ.risk_fraction(against_htf, against_fund)
    eurusd = None
    eu = db.get(Instrument, "EURUSD")
    if eu is not None:
        eurusd = instrument_view(db, eu, set(), None)["price"]
    pos = None
    if setup:
        try:
            pos = SZ.position_size(
                user.account_size,
                rf,
                setup["entry"],
                setup["stop"],
                inst.symbol,
                inst.asset_class,
                setup.get("target"),
                user.account_currency,
                eurusd,
            ).to_dict()
        except ValueError:
            pos = None
    guard = risk_today(db)

    # --- risk, explained per side (short term) and for long-term investing
    word = {1: "RAST", -1: "PAD", 0: "BOČNO / NEJASNO"}[htf_dir]
    tf_txt = ", ".join(
        f"{t} {'▲' if (bias.get(t) or {}).get('dir') == 1 else '▼'}" for t in ("W", "D", "H4", "H1") if bias.get(t)
    )
    base = (view.get("risk") or {}).get("level")
    base_pts = {"Nizak": 0, "Srednji": 1, "Visok": 2}.get(base or "", 1)

    def side_risk(d: int) -> dict:
        pts, why = base_pts, []
        why.append({"tone": "info", "text": f"Kolebanje cijene (volatilnost) je {(base or 'nepoznato').lower()}."})
        if htf_dir and d != htf_dir:
            pts += 2
            why.append({"tone": "bad", "text": f"Protiv trenda: W/D gledaju na {word.lower()} ({tf_txt})."})
        elif htf_dir:
            why.append({"tone": "good", "text": f"U smjeru trenda W/D ({tf_txt})."})
        h1 = (bias.get("H1") or {}).get("dir")
        if h1 and h1 != d:
            pts += 1
            why.append({"tone": "warn", "text": "H1 trenutačno ide suprotno."})
        if event is not None:
            pts += 1
            why.append({"tone": "warn", "text": f"Vijest visokog utjecaja u 24 h: {event.title}."})
        if fund["score"] is not None and fund["score"] * d < 0:
            pts += 1
            why.append({"tone": "bad", "text": f"Fundamenti ({fund['score']:+d}) su protiv ovog smjera."})
        elif fund["score"] is not None and fund["score"] * d > 0:
            why.append({"tone": "good", "text": f"Fundamenti ({fund['score']:+d}) podržavaju ovaj smjer."})
        tgt_keys = ("PDH", "PWH") if d > 0 else ("PDL", "PWL")
        risk_dist = 1.5 * a if a else None
        has_tgt = bool(
            price
            and risk_dist
            and any((lv - price) * d >= risk_dist for lv in (levels.get(k) for k in tgt_keys) if lv is not None)
        )
        if not has_tgt:
            pts += 1
            why.append({"tone": "warn", "text": "Nema likvidnosti (PDH/PWH ili PDL/PWL) dovoljno daleko za cilj ≥ 1R."})
        lvl = "Nizak" if pts <= 1 else "Srednji" if pts <= 3 else "Visok"
        return {"level": lvl, "points": pts, "reasons": why}

    long_r, short_r = side_risk(1), side_risk(-1)
    # long term: buy and hold for months
    lt_why, lt_pts = [], base_pts
    applicable = inst.asset_class not in ("fx",)
    closes = [c.close for c in ser["D"]]
    if len(closes) >= 200:
        sma200 = sum(closes[-200:]) / 200
        if closes[-1] < sma200:
            lt_pts += 1
            lt_why.append({"tone": "bad", "text": "Cijena je ispod prosjeka zadnjih 200 dana (dugoročni trend dolje)."})
        else:
            lt_why.append({"tone": "good", "text": "Cijena je iznad prosjeka zadnjih 200 dana (dugoročni trend gore)."})
    if (bias.get("W") or {}).get("dir") == -1:
        lt_pts += 1
        lt_why.append({"tone": "warn", "text": "Tjedni smjer je trenutačno prema dolje."})
    if fund["score"] is not None:
        lt_pts += 1 if fund["score"] < 0 else 0
        lt_why.append({"tone": "good" if fund["score"] >= 0 else "bad", "text": f"Fundamenti {fund['score']:+d}."})
    ir = view.get("risk") or {}
    for f in (ir.get("factors") or [])[:2]:
        lt_why.append({"tone": "info", "text": f"{f['label']}: {f['display']}."})
    lt_level = "Nizak" if lt_pts <= 1 else "Srednji" if lt_pts <= 2 else "Visok"
    if not applicable:
        lt_why = [
            {
                "tone": "info",
                "text": "Valutni par nije dugoročno ulaganje (nema dividende ni rasta vrijednosti); samo trading.",
            }
        ]
        lt_level = "—"
    long_term = {"level": lt_level, "reasons": lt_why, "applicable": applicable}

    d_setup = setup["dir"] if setup else 0
    level = (long_r if d_setup > 0 else short_r)["level"] if setup else "Srednji"
    reasons = (long_r if d_setup > 0 else short_r)["reasons"] if setup else []

    if setup is None:
        summary = {"tone": "info", "text": "Nema dovoljno podataka za procjenu smjera (nema svijeća)."}
    else:
        sig_txt = (
            "Aktivan signal: " + ("KUPNJA" if d_setup > 0 else "PRODAJA") + ". " if setup["source"] == "signal" else ""
        )
        lt = f" Dugoročno ulaganje: {lt_level.lower()} rizik." if applicable else ""
        tone = "bad" if long_r["level"] == "Visok" and short_r["level"] == "Visok" else "warn"
        summary = {
            "tone": tone,
            "text": f"{sig_txt}Trend (W/D): {word}. Kupnja sada: {long_r['level'].lower()} rizik; "
            f"prodaja (short): {short_r['level'].lower()} rizik.{lt}",
        }

    return {
        "symbol": inst.symbol,
        "name": inst.name,
        "asset_class": inst.asset_class,
        "currency": inst.currency,
        "price": price,
        "change_1d": view["change_1d"],
        "as_of": view["as_of"],
        "is_demo": view["is_demo"],
        "source": view["source"],
        "status": view["status"],
        "summary": summary,
        "risk": {
            "level": level,
            "short_term": {"long": long_r, "short": short_r, "trend": word},
            "long_term": long_term,
            "base_level": base,
            "risk_fraction": rf,
            "setup": setup,
            "position": pos,
            "guard": guard,
            "account": user.account_size,
            "account_currency": user.account_currency,
            "atr_h1": a,
            "instrument_risk": view.get("risk"),
        },
        "reasons": reasons,
        "bias": bias,
        "htf_dir": htf_dir,
        "levels": levels,
        "fvg_h4": fvg_h4,
        "narrative_tf": narrative_tf,
        "entry_tf": entry_tf,
        "fundamentals": fund,
        "against_fundamentals": against_fund,
        "news": news,
        "event": {"title": event.title, "time": event.published_at.isoformat()} if event is not None else None,
        "strategy_validated": False,
    }
