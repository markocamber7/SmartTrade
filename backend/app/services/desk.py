"""Desktop "control room" data: top bar status, ticker, core (sources → outputs), lab, signal desk, chart overlays.

Every count comes from the database, the worker's last run status or committed lab results. Missing sources are
reported as missing (never filled with invented numbers)."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import state
from app.core.config import get_settings
from app.models import Instrument, NewsItem, NotificationLog, ScanResult, TradeSignal, User
from app.services import analysis as A
from app.services import forward as FW
from app.services.ai import tokens_used_today
from app.services.market import LIVE_MAX_AGE, get_series, instrument_view
from app.services.providers.base import CandleDTO
from app.services.providers.registry import live_providers

LAB_SUMMARY = Path(__file__).resolve().parents[2] / "lab" / "output" / "lab_summary.json"
FORWARD_START = datetime(2026, 12, 1, tzinfo=UTC)
PAPER_DAYS = 30
DESK_SYMBOLS = ["EURUSD", "GBPUSD", "XAUUSD", "BTCUSDT", "ETHUSDT", "SPY", "VWCE", "AAPL"]


@lru_cache(maxsize=2)
def _lab(mtime: float) -> dict:
    return json.loads(LAB_SUMMARY.read_text()) if LAB_SUMMARY.exists() else {}


def lab_summary() -> dict:
    return _lab(LAB_SUMMARY.stat().st_mtime if LAB_SUMMARY.exists() else 0.0)


def _day0() -> datetime:
    now = datetime.now(UTC)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _hourly(times: list[datetime], hours: int = 12) -> list[int]:
    now = datetime.now(UTC)
    out = [0] * hours
    for t in times:
        t = t if t.tzinfo else t.replace(tzinfo=UTC)
        k = int((now - t).total_seconds() // 3600)
        if 0 <= k < hours:
            out[hours - 1 - k] += 1
    return out


# ------------------------------------------------------------------ sources and outputs
def sources(db: Session) -> list[dict]:
    s = get_settings()
    last = state.get("news_refresh", {}) or {}
    st = last.get("sources", {})
    since = datetime.now(UTC) - timedelta(hours=24)
    rows = db.scalars(select(NewsItem).where(NewsItem.published_at >= since - timedelta(days=7))).all()

    def status_of(name: str, configured: bool) -> str:
        if not configured:
            return "nema ključa"
        txt = st.get(name)
        if txt is None:
            return "čeka prvo čitanje"
        return "radi" if txt.startswith("ok") else "greška"

    def recent(pred) -> list[datetime]:
        return [r.created_at for r in rows if pred(r) and r.created_at and r.created_at >= since]

    news_t = recent(lambda r: r.kind in ("NEWS", "BIG_NEWS", "MARKET"))
    cal_t = recent(lambda r: r.kind == "CALENDAR")
    providers = live_providers(get_settings())
    market_ok = bool(providers)
    market_detail = ", ".join(p.name for p in providers) if providers else "samo DEMO podaci"
    if s.twelvedata_api_key:
        from app.services.providers import twelvedata as TD

        u = TD.usage()
        market_detail += f" · Twelve Data danas {u['used']}/{u['limit']} poziva"
        if u["exhausted"]:
            market_ok = False
            market_detail += f" · dnevni limit potrošen, {TD.RESET_TEXT}"
        elif u["last_error"]:
            market_detail += f" · zadnja greška: {u['last_error']}"
    out = [
        {
            "key": "news",
            "label": "VIJESTI (RSS)",
            "status": status_of("rss", s.enable_rss),
            "today": len(news_t),
            "spark": _hourly(news_t),
            "detail": st.get("rss", ""),
        },
        {
            "key": "calendar",
            "label": "KALENDAR",
            "status": status_of("calendar", s.enable_calendar),
            "today": len(cal_t),
            "spark": _hourly(cal_t),
            "detail": st.get("calendar", ""),
        },
        _fred_source(),
        _cot_source(),
        _cg_source(),
        {
            "key": "market",
            "label": "CIJENE",
            "status": "radi" if market_ok else ("greška" if providers else "demo"),
            "today": None,
            "spark": [],
            "detail": market_detail,
        },
    ]
    return out


def _fred_source() -> dict:
    d = state.get("fred_macro") or {}
    n = len(d.get("series") or {})
    st = (
        "radi" if n else ("greška" if d.get("error") and "još nije" not in str(d.get("error")) else "čeka prvo čitanje")
    )
    return {
        "key": "fred",
        "label": "FRED · MAKRO",
        "status": st,
        "today": n or None,
        "spark": [],
        "detail": (
            f"FRED ({'službeni API s ključem' if d.get('via') == 'api' else 'javni CSV, bez ključa'}): {n} serija"
            if n
            else str(d.get("error") or "")
        ),
    }


def _cot_source() -> dict:
    from app.services import cot as COT

    d = COT.latest()
    n = len(d.get("contracts") or {})
    st = "radi" if n else ("greška" if d.get("error") and "još nije" not in d["error"] else "čeka prvo čitanje")
    return {
        "key": "cot",
        "label": "COT",
        "status": st,
        "today": n or None,
        "spark": [],
        "detail": f"CFTC: {n} ugovora" if n else (d.get("error") or ""),
    }


def _cg_source() -> dict:
    d = state.get("crypto_fund") or {}
    n = len(d.get("coins") or {})
    st = "radi" if n else ("greška" if d.get("error") else "čeka prvo čitanje")
    return {
        "key": "coingecko",
        "label": "KRIPTO FUNDAMENTI",
        "status": st,
        "today": n or None,
        "spark": [],
        "detail": f"CoinGecko: {n} coinova" if n else (d.get("error") or ""),
    }


def _cot_module(symbol: str) -> dict:
    from app.services import cot as COT

    sc, why = COT.for_symbol(symbol)
    if sc is None:
        return {"key": "cot", "label": "COT", "value": "nema ugovora ili nije pročitan", "state": "nema"}
    return {"key": "cot", "label": "COT", "value": f"{sc:+.1f} σ · CFTC".replace(".", ","), "state": "ok"}


def _macro_module(an: dict) -> dict:
    srcs = an["fundamentals"].get("sources") or []
    ok = "FRED" in srcs
    return {
        "key": "macro",
        "label": "MAKRO",
        "value": "FRED: prinosi, dolar" if ok else "FRED još nije pročitan",
        "state": "ok" if ok else "nema",
    }


def outputs(db: Session) -> list[dict]:
    d0 = _day0()
    since = datetime.now(UTC) - timedelta(hours=12)
    sig = db.scalars(
        select(TradeSignal.created_at).where(TradeSignal.created_at >= since, TradeSignal.user_id.is_(None))
    ).all()
    notes = db.scalars(select(NotificationLog.created_at).where(NotificationLog.created_at >= since)).all()
    scans = db.scalars(select(ScanResult.created_at).where(ScanResult.created_at >= since)).all()
    n = lambda model: db.scalar(select(func.count()).select_from(model).where(model.created_at >= d0)) or 0  # noqa: E731
    return [
        {
            "key": "signals",
            "label": "SIGNALI",
            "today": n(TradeSignal),
            "spark": _hourly(list(sig)),
            "sub": "faze setupa",
        },
        {
            "key": "alerts",
            "label": "OBAVIJESTI",
            "today": n(NotificationLog),
            "spark": _hourly(list(notes)),
            "sub": "push odluke",
        },
        {
            "key": "fund",
            "label": "FUNDAMENTI",
            "today": n(ScanResult),
            "spark": _hourly(list(scans)),
            "sub": "rezultati skenera",
        },
    ]


# ------------------------------------------------------------------ top bar + ticker
def status(db: Session, user: User) -> dict:
    s = get_settings()
    srcs = sources(db)
    running = sum(1 for x in srcs if x["status"] == "radi")
    days = max(0, (datetime.now(UTC) - FORWARD_START).days + 1)
    fw = FW.view()
    guard = A.risk_today(db)
    pending = (
        db.scalar(
            select(func.count())
            .select_from(TradeSignal)
            .where(
                TradeSignal.phase == "order_ready", TradeSignal.created_at >= datetime.now(UTC) - timedelta(hours=24)
            )
        )
        or 0
    )
    lab = lab_summary()
    any_demo = not live_providers(get_settings()) or not s.oanda_api_key and not s.twelvedata_api_key
    return {
        "time": datetime.now(UTC).isoformat(),
        "sources_running": running,
        "sources_total": len(srcs),
        "paper_day": min(days, PAPER_DAYS),
        "paper_days": PAPER_DAYS,
        "paper_trades": len(fw.get("trades", [])),
        "risk_used_today": guard["used_today"],
        "risk_limit": 0.02,
        "guard": guard,
        "decisions_pending": pending,
        "ai_tokens_today": tokens_used_today(db),
        "ai_token_budget": s.ai_daily_token_budget,
        "ai_enabled": bool(s.anthropic_api_key),
        "lab_configs": lab.get("configs_real", 0),
        "any_demo": any_demo,
        "account": user.account_size,
        "account_currency": user.account_currency,
    }


def ticker(db: Session, limit: int = 30) -> list[dict]:
    ev: list[dict] = []
    for n in db.scalars(select(NewsItem).order_by(NewsItem.created_at.desc()).limit(12)):
        ev.append(
            {
                "time": (n.published_at if n.kind == "CALENDAR" else n.created_at).isoformat(),
                "kind": "KALENDAR" if n.kind == "CALENDAR" else "VIJEST",
                "text": f"{n.title} · {n.source}",
            }
        )
    for t in db.scalars(
        select(TradeSignal).where(TradeSignal.user_id.is_(None)).order_by(TradeSignal.created_at.desc()).limit(8)
    ):
        tag = "DEMO " if t.is_demo else ""
        ev.append(
            {
                "time": t.created_at.isoformat(),
                "kind": "SIGNAL",
                "text": f"{tag}{t.symbol} {t.direction.upper()} · {t.phase}",
            }
        )
    for nl in db.scalars(select(NotificationLog).order_by(NotificationLog.created_at.desc()).limit(8)):
        ev.append(
            {"time": nl.created_at.isoformat(), "kind": "PUSH" if nl.status == "sent" else "UTIŠANO", "text": nl.title}
        )
    last = state.get("news_refresh")
    if last:
        for name, txt in (last.get("sources") or {}).items():
            if not str(txt).startswith("ok"):
                ev.append({"time": last.get("at"), "kind": "GREŠKA", "text": f"izvor {name}: {str(txt)[:120]}"})
    ev.sort(key=lambda e: e["time"] or "", reverse=True)
    lab = lab_summary()
    for e in (lab.get("events") or [])[:4]:
        ev.append({"time": lab.get("generated_at"), "kind": "TEST", "text": f"krug {e['round']}: {e['text']}"})
    return ev[:limit]


# ------------------------------------------------------------------ overview
def overview(db: Session, user: User) -> dict:
    lab = lab_summary()
    fw = FW.view()
    trades = fw.get("trades", [])
    rs = [float(t["r"]) for t in trades if isinstance(t, dict) and t.get("r") is not None]
    sig = db.scalars(
        select(TradeSignal).where(TradeSignal.user_id.is_(None)).order_by(TradeSignal.created_at.desc()).limit(1)
    ).first()
    contexts = []
    for sym in DESK_SYMBOLS[:6]:
        inst = db.get(Instrument, sym)
        if inst is None:
            continue
        ser = A.series_for(db, sym)
        bias = {tf: (A.tf_bias(ser[tf]) or {}).get("dir") for tf in ("W", "D", "H4", "H1")}
        f = A._fundamentals(db, inst)
        v = instrument_view(db, inst, set(), None)
        contexts.append(
            {
                "symbol": sym,
                "name": inst.name,
                "bias": bias,
                "fund": f["score"],
                "is_demo": v["is_demo"],
                "price": v["price"],
                "change_1d": v["change_1d"],
            }
        )
    return {
        "funnel": {
            "ideas": lab.get("configs_real", 0) + lab.get("configs_random_search", 0),
            "tested": lab.get("configs_real", 0),
            "passed_filter": lab.get("passed_filter", 0),
            "passed_test": lab.get("approved", 0),
            "paper_trades": len(trades),
            "paper_day": min(max(0, (datetime.now(UTC) - FORWARD_START).days + 1), PAPER_DAYS),
            "mean_r": (sum(rs) / len(rs)) if len(rs) >= 30 else None,
            "paper_n": len(rs),
        },
        "active_signal": {
            "symbol": sig.symbol,
            "direction": sig.direction,
            "phase": sig.phase,
            "entry": sig.entry,
            "stop": sig.stop,
            "target": sig.target,
            "rr": sig.rr,
            "is_demo": sig.is_demo,
            "created_at": sig.created_at.isoformat(),
        }
        if sig
        else None,
        "sources": sources(db),
        "outputs": outputs(db),
        "contexts": contexts,
        "strategy_status": "live test",
        "guard": A.risk_today(db),
    }


# ------------------------------------------------------------------ lab screens
def lab_view() -> dict:
    lab = lab_summary()
    if not lab:
        return {"status": "no_data"}
    from engine.strategies.registry import FAMILIES

    hist = lab.get("histdata_m1_rows", {})
    stations = [
        {
            "key": "data",
            "no": "01",
            "name": "Podaci",
            "state": "ok",
            "value": f"{sum(hist.values()) / 1e6:.1f} mln".replace(".", ","),
            "sub": "M1 svijeće " + " · ".join(hist) + " (HistData)",
            "detail": {"Svijeće": sum(hist.values()), "Parovi": len(hist), "Kripto/zlato": "Binance M5 + D (Binance)"},
        },
        {
            "key": "blocks",
            "no": "02",
            "name": "Građevni blokovi",
            "state": "ok",
            "value": str(len(FAMILIES)),
            "sub": "detektori: FVG, sweep, CISD, SMT, bias…",
            "detail": {"Obitelji": len(FAMILIES)},
        },
        {
            "key": "queue",
            "no": "03",
            "name": "Red čekanja",
            "state": "ok",
            "value": "0",
            "sub": "krugovi se pokreću ručno, nakon predregistracije",
            "detail": {"Na čekanju": 0},
        },
        {
            "key": "engine",
            "no": "04",
            "name": "Motor",
            "state": "radi",
            "value": str(lab.get("configs_real", 0)),
            "sub": "konfiguracija backtestirano (FX, kripto, zlato)",
            "detail": lab.get("by_market", {}),
        },
        {
            "key": "checks",
            "no": "05",
            "name": "Provjere",
            "state": "ok",
            "value": f"{100 * (1 - lab.get('passed_filter', 0) / max(1, lab.get('configs_real', 1))):.1f} %".replace(
                ".", ","
            ),
            "sub": "odbačeno u filterima (troškovi, n ≥ 30, validacija)",
            "detail": dict(lab.get("rejection_reasons", [])),
        },
        {
            "key": "control",
            "no": "06",
            "name": "Kontrola",
            "state": "ok",
            "value": str(lab.get("configs_control", 0)),
            "sub": "kontrolnih testova na nasumičnim podacima",
            "detail": {
                "Random walk": lab.get("configs_control", 0),
                "Live = backtest": "tests/test_reproducibility.py",
            },
        },
        {
            "key": "book",
            "no": "07",
            "name": "Knjiga strategija",
            "state": "ok",
            "value": str(lab.get("approved", 0)),
            "sub": f"odobreno, {lab.get('configs_real', 0)} odbačeno",
            "detail": {
                b["name"] + f" (krug {b['round']})": f"n={b['n']}, Ø {b['mean_r']:+.3f} R, p={b['p']:.4f}"
                for b in lab.get("strategy_book", [])
            },
        },
    ]
    return {
        "status": "ok",
        "generated_at": lab.get("generated_at"),
        "kpi": {
            "tested": lab.get("configs_real", 0),
            "random_search": lab.get("configs_random_search", 0),
            "passed_filter": lab.get("passed_filter", 0),
            "tests_opened": lab.get("tests_opened", 0),
            "approved": lab.get("approved", 0),
        },
        "stations": stations,
        "rejection_reasons": lab.get("rejection_reasons", []),
        "events": lab.get("events", []),
        "strategy_book": lab.get("strategy_book", []),
    }


def curves() -> dict:
    lab = lab_summary()
    cs = lab.get("curves", [])
    tested = len(cs)
    oos = [c for c in cs if c.get("mean_r_oos") is not None]
    return {
        "status": "ok" if cs else "no_data",
        "curves": cs,
        "note": lab.get("note", ""),
        "stats": {
            "tested": tested,
            "passed_filter": lab.get("passed_filter", 0),
            "mean_r_is": (sum(c["mean_r_is"] for c in cs) / tested) if tested else None,
            "mean_r_oos": (sum(c["mean_r_oos"] for c in oos) / len(oos)) if oos else None,
            "oos_n": len(oos),
            "held_share": (sum(1 for c in oos if c["mean_r_oos"] > 0) / len(oos)) if oos else None,
        },
    }


# ------------------------------------------------------------------ signal desk
def _tag(an: dict, sig: TradeSignal | None) -> str:
    if sig is not None:
        return "SIGNAL LONG" if sig.direction == "long" else "SIGNAL SHORT"
    if an["asset_class"] in ("etf",):
        return "PRAĆENJE"
    if an["against_fundamentals"] or an["risk"]["level"] == "Visok":
        return "PAZI"
    if an["fvg_h4"]:
        return "ČEKA ZONU"
    return "NEMA SETUPA"


def desk(db: Session, user: User, symbol: str) -> dict:
    cards = []
    for sym in DESK_SYMBOLS:
        inst = db.get(Instrument, sym)
        if inst is None:
            continue
        res = get_series(db, sym, "15m", 40)
        v = instrument_view(db, inst, set(), None)
        cards.append(
            {
                "symbol": sym,
                "name": inst.name,
                "asset_class": inst.asset_class,
                "price": v["price"],
                "change_1d": v["change_1d"],
                "is_demo": v["is_demo"],
                "candles": [
                    {"t": int(c.ts.timestamp()), "o": c.open, "h": c.high, "l": c.low, "c": c.close}
                    for c in res.candles
                ],
            }
        )
    an = A.analyse(db, user, symbol)
    sig = A._live_signal(db, symbol)
    for c in cards:
        if c["symbol"] == symbol:
            c["tag"] = _tag(an, sig)
            c["rr"] = (an["risk"]["position"] or {}).get("rr")
        else:
            s2 = A._live_signal(db, c["symbol"])
            c["tag"] = ("SIGNAL LONG" if s2.direction == "long" else "SIGNAL SHORT") if s2 else None
    b = an["bias"]
    fund = an["fundamentals"]
    pos = an["risk"]["position"] or {}
    guard = an["risk"]["guard"]
    news = an["news"]
    lv = an["levels"]
    fvg = an["fvg_h4"]

    def bd(tf: str) -> str:
        x = b.get(tf)
        return "nema podataka" if not x else ("▲ prema " if x["dir"] > 0 else "▼ prema ") + f"{x['target']:.5g}"

    sig_state = "nema" if sig is None else sig.phase
    modules = [
        {
            "key": "bias",
            "label": "BIAS W / D",
            "value": f"W {bd('W')} · D {bd('D')}",
            "state": "ok" if b.get("W") else "nema",
        },
        {
            "key": "liq",
            "label": "LIKVIDNOST",
            "value": " · ".join(f"{k} {v:.5g}" for k, v in lv.items() if k in ("PDH", "PDL")) or "nema podataka",
            "state": "ok" if lv else "nema",
        },
        {
            "key": "fvg",
            "label": "FVG H4",
            "value": f"{fvg['bottom']:.5g} – {fvg['top']:.5g}" if fvg else "nema otvorenog FVG-a",
            "state": "ok" if fvg else "nema",
        },
        {
            "key": "sweep",
            "label": "SWEEP + CISD",
            "value": f"faza: {sig_state}" if sig else f"čeka ({an['entry_tf']})",
            "state": "aktivno" if sig else "čeka",
        },
        {
            "key": "smt",
            "label": "SMT",
            "value": "EUR/GBP divergencija (u strategiji)" if an["asset_class"] == "fx" else "nema para za SMT",
            "state": "ok" if an["asset_class"] == "fx" else "nema",
        },
        {
            "key": "guard",
            "label": "ČUVAR RIZIKA",
            "value": f"{guard['used_today'] * 100:.1f} % od 2 % · {guard['reason']}".replace(".", ","),
            "state": "ok" if guard["allowed"] else "upozorenje",
        },
        {
            "key": "fund",
            "label": "FUNDAMENTI",
            "value": (f"{fund['score']:+d}" if fund["score"] is not None else "nema podataka"),
            "state": "upozorenje" if an["against_fundamentals"] else ("ok" if fund["score"] is not None else "nema"),
        },
        _macro_module(an),
        _cot_module(symbol),
        {
            "key": "news",
            "label": "VIJESTI",
            "value": f"{len(news)} povezanih" if news else "nema podataka",
            "state": "ok" if news else "nema",
        },
        {
            "key": "cal",
            "label": "KALENDAR",
            "value": an["event"]["title"][:40] if an["event"] else "nema događaja visokog utjecaja (24 h)",
            "state": "upozorenje" if an["event"] else "ok",
        },
        {
            "key": "sizer",
            "label": "SIZER",
            "value": (
                f"{pos['size']:g} {pos['size_unit']} · R:R 1:{pos['rr']:.1f}"
                if pos.get("size") is not None and pos.get("rr")
                else (f"{pos['size']:g} {pos['size_unit']}" if pos.get("size") is not None else "nema podataka")
            ),
            "state": "ok" if pos.get("size") else "nema",
        },
    ]
    decision = "NEMA"
    if sig is not None:
        decision = "LONG" if sig.direction == "long" else "SHORT"
    ladder = []
    for k in ("PWH", "PDH"):
        if k in lv:
            ladder.append({"label": k, "price": lv[k]})
    if fvg:
        ladder.append(
            {"label": "FVG H4", "price": (fvg["bottom"] + fvg["top"]) / 2, "range": [fvg["bottom"], fvg["top"]]}
        )
    if an["price"] is not None:
        ladder.append({"label": "CIJENA", "price": an["price"], "current": True})
    for k in ("PDL", "PWL"):
        if k in lv:
            ladder.append({"label": k, "price": lv[k]})
    ladder.sort(key=lambda x: -x["price"])
    d = (an["risk"]["setup"] or {}).get("dir", an["htf_dir"] or 0)

    def agree(x: int | None) -> int | None:
        return None if x is None or not d else (1 if x == d else -1)

    radar = [
        {"axis": "W", "v": agree((b.get("W") or {}).get("dir"))},
        {"axis": "D", "v": agree((b.get("D") or {}).get("dir"))},
        {"axis": "H4", "v": agree((b.get("H4") or {}).get("dir"))},
        {"axis": "H1", "v": agree((b.get("H1") or {}).get("dir"))},
        {
            "axis": "FUND",
            "v": None
            if fund["score"] is None
            else (1 if fund["score"] * d > 0 else -1 if fund["score"] * d < 0 else 0),
        },
        {"axis": "VIJESTI", "v": None if not news else 0},
        {"axis": "RIZIK", "v": 1 if an["risk"]["level"] == "Nizak" else 0 if an["risk"]["level"] == "Srednji" else -1},
        {"axis": "KAL.", "v": -1 if an["event"] else 1},
        {"axis": "COT", "v": None},
    ]
    return {
        "symbol": symbol,
        "analysis": an,
        "cards": cards,
        "modules": modules,
        "decision": decision,
        "tag": _tag(an, sig),
        "ladder": ladder,
        "radar": radar,
        "log": ticker(db, 40),
    }


# ------------------------------------------------------------------ chart
TF_MAP = {
    "M1": "1m",
    "M5": "5m",
    "M15": "15m",
    "M30": "15m",
    "H1": "1h",
    "H2": "1h",
    "H4": "4h",
    "D": "1d",
    "W": "1d",
    "MN": "1d",
}
_AGG_S = {"M30": 1800, "H2": 7200}  # built from the smaller timeframe the sources deliver


def _bucket(candles: list[CandleDTO], key) -> list[CandleDTO]:
    out: list[CandleDTO] = []
    last = None
    for c in candles:
        k = key(c)
        if out and k == last:
            b = out[-1]
            out[-1] = CandleDTO(
                b.ts, b.open, max(b.high, c.high), min(b.low, c.low), c.close, (b.volume or 0) + (c.volume or 0)
            )
        else:
            out.append(CandleDTO(c.ts, c.open, c.high, c.low, c.close, c.volume or 0))
            last = k
    return out


def aggregate(candles: list[CandleDTO], tf: str) -> list[CandleDTO]:
    """Sorted, without duplicate times, and grouped into M30 / H2 / W / MN when asked."""
    seen: dict[int, CandleDTO] = {}
    for c in candles:
        seen[int(c.ts.timestamp())] = c
    clean = [seen[t] for t in sorted(seen)]
    if tf in _AGG_S:
        step = _AGG_S[tf]
        return _bucket(clean, lambda c: int(c.ts.timestamp()) // step)
    if tf == "W":
        return _bucket(clean, lambda c: tuple(c.ts.isocalendar()[:2]))
    if tf == "MN":
        return _bucket(clean, lambda c: (c.ts.year, c.ts.month))
    return clean


SESSIONS_UTC = [("Azija", 0, 6), ("London", 7, 10), ("New York", 13, 16)]


def _histdata(symbol: str, tf: str, around: int | None = None) -> list[CandleDTO]:
    """HistData candles: the last ~600 bars, or a window around a chosen time (for replaying past trades)."""
    import pandas as pd

    from engine.data import available_years, load_m1, resample

    years = available_years(symbol)
    if not years:
        return []
    year = years[-1]
    if around:
        y = pd.Timestamp(around, unit="s", tz="UTC").year
        year = y if y in years else year
    m1 = load_m1(symbol, [year])
    rule = {"M1": None, "M30": "M15", "H2": "H1", "W": "D", "MN": "D"}.get(tf, tf)
    full = m1 if rule is None else resample(m1, rule)
    n = {"W": 2000, "MN": 4000, "M30": 1200, "H2": 1200}.get(tf, 600)
    if around and year in years:
        k = int(full.index.searchsorted(pd.Timestamp(around, unit="s", tz="UTC")))
        df = full.iloc[max(0, k - n // 2) : k + n // 2]
    else:
        df = full.tail(n)
    return [
        CandleDTO(ts.to_pydatetime(), float(r.open), float(r.high), float(r.low), float(r.close), 0.0)
        for ts, r in df.iterrows()
    ]


def daily_from(c: list[CandleDTO]) -> list[CandleDTO]:
    """Daily candles built from the shown series (keeps PDH/PDL consistent with what is on the chart)."""
    out: list[CandleDTO] = []
    for x in c:
        if out and out[-1].ts.date() == x.ts.date():
            b = out[-1]
            out[-1] = CandleDTO(b.ts, b.open, max(b.high, x.high), min(b.low, x.low), x.close, 0.0)
        else:
            out.append(CandleDTO(x.ts, x.open, x.high, x.low, x.close, 0.0))
    return out


def sweeps_and_cisd(c: list[CandleDTO], lookback: int = 300) -> list[dict]:
    """Marko's definitions on the shown timeframe: sweep = wick beyond the previous candle's low/high while the body
    stays inside; CISD = a later close beyond the opposite side of that previous candle (within 20 candles)."""
    out: list[dict] = []
    n = len(c)
    start = max(11, n - lookback)
    used: set[int] = set()
    for i in range(start, n):
        a, b = c[i - 1], c[i]
        for d in (1, -1):
            if d > 0:
                swept = b.low < min(x.low for x in c[i - 10 : i]) and min(b.open, b.close) >= a.low
            else:
                swept = b.high > max(x.high for x in c[i - 10 : i]) and max(b.open, b.close) <= a.high
            if not swept:
                continue
            level = a.high if d > 0 else a.low
            for j in range(i + 1, min(n, i + 21)):
                if (c[j].close > level) if d > 0 else (c[j].close < level):
                    if j not in used:
                        used.add(j)
                        out.append(
                            {"kind": "S", "time": int(b.ts.timestamp()), "dir": d, "price": b.low if d > 0 else b.high}
                        )
                        out.append({"kind": "C", "time": int(c[j].ts.timestamp()), "dir": d, "price": level})
                    break
    # keep the most recent few so the chart stays readable
    return out[-12:]


def chart(db: Session, symbol: str, tf: str, source: str = "live", around: int | None = None) -> dict:
    inst = db.get(Instrument, symbol)
    if inst is None:
        raise KeyError(symbol)
    if tf not in TF_MAP:
        raise ValueError(tf)
    is_demo, src, why = False, source, ""
    if source == "histdata":
        try:
            candles = _histdata(symbol, tf, around)
        except FileNotFoundError:
            candles = []
        src = "HistData M1 (povijest, isti izvor kao backtest)"
    else:
        base = TF_MAP[tf]
        res = get_series(db, symbol, base, 1000 if tf in ("M30", "H2", "MN") else 500, max_age_s=LIVE_MAX_AGE.get(base))
        candles, is_demo, src = res.candles, res.is_demo, res.source
        why = res.message
    candles = aggregate(candles, tf)
    if not candles:
        return {
            "symbol": symbol,
            "tf": tf,
            "status": "no_data",
            "message": why or "izvor još nije vratio svijeće (pokušaj drugi timeframe ili za par minuta)",
            "candles": [],
            "is_demo": is_demo,
            "source": src,
            "levels": {},
            "fvgs": [],
            "sessions": [],
            "marks": [],
            "lines": [],
            "histdata_available": False,
        }
    dser = daily_from(candles) if tf not in ("D", "W", "MN") else candles
    if source == "histdata" and around:
        dser = [c for c in dser if c.ts.timestamp() <= around] or dser
    levels = A.liquidity_levels(dser)
    fvgs = []
    for k in range(2, len(candles)):
        a, cc = candles[k - 2], candles[k]
        if cc.low > a.high:
            z = (a.high, cc.low, 1)
        elif cc.high < a.low:
            z = (cc.high, a.low, -1)
        else:
            continue
        later = candles[k + 1 :]
        filled_at = next((x for x in later if (x.close < z[0] if z[2] > 0 else x.close > z[1])), None)
        if filled_at is None:
            fvgs.append({"from": int(candles[k - 1].ts.timestamp()), "bottom": z[0], "top": z[1], "dir": z[2]})
    fvgs = fvgs[-6:]
    sessions = []
    if tf in ("M1", "M5", "M15", "M30", "H1", "H2"):
        days = sorted({c.ts.date() for c in candles})[-5:]
        for day in days:
            for name, h0, h1 in SESSIONS_UTC:
                t0 = int(datetime(day.year, day.month, day.day, h0, tzinfo=UTC).timestamp())
                t1 = int(datetime(day.year, day.month, day.day, h1, tzinfo=UTC).timestamp())
                sessions.append({"name": name, "from": t0, "to": t1})
    marks = sweeps_and_cisd(candles)
    c1 = None
    if fvgs:
        zz = fvgs[-1]
        for c in candles:
            ts = int(c.ts.timestamp())
            if ts > zz["from"] and c.low <= zz["top"] and c.high >= zz["bottom"]:
                c1 = {"kind": "C1", "time": ts, "price": c.high if zz["dir"] > 0 else c.low}
                break
    sig = A._live_signal(db, symbol)
    lines = []
    if sig is not None and sig.entry and sig.stop:
        lines = [{"label": "Ulaz", "price": sig.entry}, {"label": "Stop", "price": sig.stop}]
        if sig.target:
            lines.append({"label": "Cilj", "price": sig.target})
    return {
        "symbol": symbol,
        "tf": tf,
        "status": "ok",
        "is_demo": is_demo,
        "source": src,
        "candles": [
            {
                "time": int(c.ts.timestamp()),
                "open": c.open,
                "high": c.high,
                "low": c.low,
                "close": c.close,
                "volume": float(getattr(c, "volume", 0) or 0),
            }
            for c in candles
        ],
        "levels": levels,
        "fvgs": fvgs,
        "sessions": sessions,
        "marks": marks + ([c1] if c1 else []),
        "lines": lines,
        "histdata_available": inst.symbol in lab_summary().get("histdata_m1_rows", {}),
    }


# ------------------------------------------------------------------ macro (FRED) and data reliability
MACRO_READ = {
    "DFF": "Viša stopa Feda = jači dolar, teže za dionice i zlato.",
    "DGS2": "Rast kratkih prinosa = tržište očekuje strožu Fed politiku (dolar gore).",
    "DGS10": "Rast dugih prinosa pritišće dionice rasta (Nasdaq) i nekretnine.",
    "T10Y2Y": "Negativna krivulja (inverzija) često prethodi recesiji.",
    "DFII10": "Rast realnih prinosa je najveći protivnik zlata.",
    "DTWEXBGS": "Jači dolar = slabiji EUR/USD, GBP/USD i zlato.",
    "VIXCLS": "VIX iznad 25 = strah; dionice volatilnije, rizik veći.",
    "DCOILWTICO": "Skuplja nafta = viša inflacija; dobro za energetske dionice (XLE).",
    "BAMLH0A0HYM2": "Širenje spreada = tržište se boji neplaćanja (risk-off).",
    "CPIAUCSL": "Inflacija iznad 2 % drži kamate visokima.",
    "UNRATE": "Rast nezaposlenosti = slabija ekonomija, Fed bliže spuštanju stopa.",
    "ECBDFR": "Razlika stopa ECB−Fed utječe na EUR/USD.",
}


def macro_view() -> dict:
    from app.services import news_desk as N

    m = N.macro_inputs(fetch=False)
    rows = []
    for sid in N.FRED_SERIES:
        lab, unit = N.FRED_LABELS.get(sid, (sid, ""))
        v = (m.get("series") or {}).get(sid)
        rows.append(
            {
                "id": sid,
                "label": lab,
                "unit": unit,
                "value": v["last"] if v else None,
                "change": v["chg20"] if v else None,
                "change_label": "promjena u mjesec dana" if v and v.get("monthly") else "promjena u 20 dana",
                "date": v["date"] if v else None,
                "meaning": MACRO_READ.get(sid, ""),
                "url": f"https://fred.stlouisfed.org/series/{sid}",
            }
        )
    return {
        "at": m.get("at"),
        "via": m.get("via"),
        "error": m.get("error"),
        "series": rows,
        "note": "Izvor: FRED (Federal Reserve Bank of St. Louis). Radnik osvježava svakih sat vremena.",
    }


def data_quality(db: Session) -> dict:
    """Per instrument: where the price comes from, how fresh it is, gaps, jumps and linked news; plus source status."""
    from app.services import analysis as AN
    from app.services.market import stored_candles
    from app.services.providers.registry import choose_provider

    last = state.get("news_refresh") or {}
    news_src = [{"name": k.removeprefix("rss:"), "status": v} for k, v in (last.get("sources") or {}).items()]
    now = datetime.now(UTC)
    rows = []
    for inst in db.scalars(select(Instrument).order_by(Instrument.asset_class, Instrument.symbol)):
        ch = choose_provider(inst.symbol, inst.asset_class)
        prov = ch.provider.name if ch.provider else "nema"
        demo = bool(ch.provider and ch.provider.is_demo)
        cs = [] if demo else stored_candles(db, inst.symbol, "1d", 90)
        age_h = None
        gaps = jumps = 0
        if cs:
            ts = cs[-1].ts if cs[-1].ts.tzinfo else cs[-1].ts.replace(tzinfo=UTC)
            age_h = round((now - ts).total_seconds() / 3600 - 24, 1)  # a daily candle is complete 24 h after it opens
            for a, b in zip(cs[:-1], cs[1:], strict=True):
                d = (b.ts - a.ts).days
                if inst.asset_class == "crypto":
                    gaps += max(0, d - 1)
                elif d > 4:  # longer than a weekend / holiday
                    gaps += 1
                if a.close and abs(b.close / a.close - 1) > (0.25 if inst.asset_class == "crypto" else 0.12):
                    jumps += 1
        n_news = len(AN._news(db, inst, limit=50))
        if demo:
            grade = "DEMO"
        elif not cs:
            grade = "nema podataka"
        elif (age_h or 0) > (30 if inst.asset_class == "crypto" else 96) or jumps:
            grade = "provjeri"
        else:
            grade = "pouzdano"
        rows.append(
            {
                "symbol": inst.symbol,
                "name": inst.name,
                "asset_class": inst.asset_class,
                "provider": prov,
                "demo": demo,
                "candles": len(cs),
                "age_h": age_h,
                "gaps": gaps,
                "jumps": jumps,
                "news_7d": n_news,
                "grade": grade,
            }
        )
    counts: dict[str, int] = {}
    for r in rows:
        g = str(r["grade"])
        counts[g] = counts.get(g, 0) + 1
    return {
        "at": now.isoformat(),
        "instruments": rows,
        "counts": counts,
        "news_sources": news_src,
        "sources": sources(db),
        "macro": macro_view(),
    }
