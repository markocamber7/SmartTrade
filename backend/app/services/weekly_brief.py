"""Tjedni presjek tržišta: last week, elements in focus with a clear BUY / SELL bias, calendar, central-bank warning.

Built only from data the app already has: the news/fundamentals score (macro, micro, news tone, COT), real daily
candles (no DEMO prices; US index CFDs fall back to the FRED daily close) and the Forex Factory calendar.
The ranking for intraday / swing / investing is a descriptive filter, not a backtested strategy.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import state
from app.models import Instrument, NewsItem, User
from app.services import market as M
from app.services import news_desk as N

CET = ZoneInfo("Europe/Zagreb")
HORIZONS = ("intraday", "swing", "invest")
HORIZON_HR = {"intraday": "Intraday (isti dan)", "swing": "Swing (dani do 2 tjedna)", "invest": "Ulaganje (mjeseci+)"}
BIAS_HR = {"BUY": "BUY · kupi", "SELL": "SELL · prodaj", "NEUTRAL": "NEUTRALNO · ne ulazi"}
CB_WORDS = (
    "rate decision",
    "interest rate",
    "monetary policy",
    "fomc",
    "cash rate",
    "policy rate",
    "official bank rate",
)
CB_NAME = {
    "USD": "Fed",
    "EUR": "ECB",
    "GBP": "BoE",
    "JPY": "BoJ",
    "AUD": "RBA",
    "NZD": "RBNZ",
    "CAD": "BoC",
    "CHF": "SNB",
}
DAYS_HR = ("Pon", "Uto", "Sri", "Čet", "Pet", "Sub", "Ned")
CACHE_S = 600
NOTE = (
    "Smjer (BUY / SELL) dolazi iz fundamenata i vijesti, ne iz tehnike. Razine su mjesečni i tjedni max/min "
    "stvarnih dnevnih svijeća. Izbor za intraday / swing / ulaganje je opisni filtar, nije backtestiran. "
    "Informativno, nije financijski savjet."
)


def bias_of(rec: str) -> str:
    return "BUY" if rec == "KUPI" else "SELL" if rec == "PRODAJ" else "NEUTRAL"


def currencies(inst: Instrument) -> list[str]:
    s = inst.symbol.upper()
    if inst.asset_class == "fx" and len(s) == 6:
        return [s[:3], s[3:]]
    if inst.asset_class == "crypto":
        return ["USD"]
    if inst.asset_class == "metal":
        return ["USD"]
    return [inst.currency or "USD"]


def _daily(db: Session, inst: Instrument, fetch: bool = True) -> dict | None:
    """Real daily closes/highs/lows, or None (never DEMO prices)."""
    res = M.get_series(db, inst.symbol, "1d", 200, fetch_if_stale=fetch)
    if res.status == "ok" and not res.is_demo and len(res.candles) >= 25:
        cs = res.candles
        return {
            "t": [c.ts for c in cs],
            "c": [float(c.close) for c in cs],
            "h": [float(c.high) for c in cs],
            "l": [float(c.low) for c in cs],
            "src": res.source,
            "ohlc": True,
        }
    from app.services import quant as QS

    sid = QS.INDEX_FRED.get(inst.symbol.upper())
    if sid is None:
        return None
    try:
        s = QS._fred(sid, wait=fetch).iloc[-200:]
    except Exception:  # FRED unreachable -> no data, not invented data
        return None
    if len(s) < 25:
        return None
    c = [float(x) for x in s.to_numpy()]
    return {"t": list(s.index.to_pydatetime()), "c": c, "h": c, "l": c, "src": f"FRED {sid}", "ohlc": False}


def _since(d: dict, days: int) -> int:
    """Index of the first candle within the last `days` calendar days (by the last candle's date)."""
    last = d["t"][-1]
    cut = last - timedelta(days=days)
    for i, t in enumerate(d["t"]):
        if t > cut:
            return i
    return len(d["t"]) - 1


def metrics(d: dict) -> dict:
    c = d["c"]
    i7, i30 = _since(d, 7), _since(d, 31)
    base_w = c[i7 - 1] if i7 > 0 else c[0]
    rets = np.diff(np.log(c[-21:]))
    if d["ohlc"]:
        rng = [(h - lo) / cl for h, lo, cl in zip(d["h"][-14:], d["l"][-14:], d["c"][-14:], strict=False) if cl]
        vol = float(np.mean(rng)) if rng else None
    else:
        vol = float(np.std(rets) * 1.6) if len(rets) > 5 else None  # ≈ daily range from close-to-close moves
    return {
        "price": c[-1],
        "as_of": d["t"][-1].date().isoformat(),
        "week_chg": c[-1] / base_w - 1,
        "mom20": c[-1] / c[-21] - 1 if len(c) > 21 else None,
        "mom126": c[-1] / c[-127] - 1 if len(c) > 127 else None,
        "vol": vol,
        "week_lo": min(d["l"][i7:]),
        "week_hi": max(d["h"][i7:]),
        "month_lo": min(d["l"][i30:]),
        "month_hi": max(d["h"][i30:]),
        "src": d["src"],
    }


def calendar_week(db: Session, now: datetime | None = None) -> list[dict]:
    """High-impact events from today to the end of the trading week (to Sunday), times in CET."""
    now = now or datetime.now(UTC)
    local = now.astimezone(CET)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=7 - start.weekday())
    rows = db.scalars(
        select(NewsItem)
        .where(NewsItem.kind == "CALENDAR", NewsItem.impact == "high")
        .where(NewsItem.published_at >= start.astimezone(UTC), NewsItem.published_at < end.astimezone(UTC))
        .order_by(NewsItem.published_at)
        .limit(80)
    ).all()
    out = []
    for n in rows:
        t = n.published_at if n.published_at.tzinfo else n.published_at.replace(tzinfo=UTC)
        lt = t.astimezone(CET)
        ccy = next((s for s in (n.symbols or []) if s != "MACRO"), "")
        title = n.title.split(": ", 1)[-1] if ": " in n.title else n.title
        out.append(
            {
                "time": t.isoformat(),
                "day": DAYS_HR[lt.weekday()],
                "date": lt.date().isoformat(),
                "hhmm": lt.strftime("%H:%M"),
                "ccy": ccy,
                "title": title,
                "central_bank": any(w in title.lower() for w in CB_WORDS),
                "is_demo": n.is_demo,
            }
        )
    return out


def _fmt_p(v: float) -> str:
    """Croatian number format: 1,9797 · 3.732,05 · 26.312,9."""
    s = f"{v:,.5f}".rstrip("0").rstrip(".") if v < 10 else f"{v:,.2f}" if v < 1000 else f"{v:,.1f}"
    return s.translate(str.maketrans({",": ".", ".": ","}))


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{v * 100:+.2f} %".replace(".", ",")


def element_card(inst: Instrument, a: dict, m: dict | None, events: list[dict]) -> dict:
    """One element written like an analyst's weekly note: bias, why, levels, plan, risk."""
    bias = bias_of(a["rec"])
    comps = a["components"]
    parts = []
    for k, lab in (("macro", "makro"), ("micro", "mikro"), ("news", "vijesti"), ("cot", "COT")):
        v = comps.get(k)
        if v is not None:
            parts.append(f"{lab} {v:+.1f}".replace(".", ","))
    total = a["total"]
    if bias == "BUY":
        head = f"Fundamenti i vijesti idu u korist rasta {inst.symbol}."
    elif bias == "SELL":
        head = f"Fundamenti i vijesti idu u korist pada {inst.symbol}."
    elif total is None:
        head = f"Za {inst.symbol} nema dovoljno fundamentalnih podataka za smjer."
    else:
        head = f"Za {inst.symbol} fundamenti nisu jasni (ocjena blizu nule): nema smjera, bolje čekati."
    why = [r["text"] for r in a.get("reasons", [])][:3]
    levels = None
    plan = None
    if m:
        levels = {
            "support": m["month_lo"],
            "resistance": m["month_hi"],
            "week_lo": m["week_lo"],
            "week_hi": m["week_hi"],
        }
        sup, res = _fmt_p(m["month_lo"]), _fmt_p(m["month_hi"])
        if bias == "BUY":
            plan = (
                f"Kupnju tražiti na povlačenju prema podršci (tjedni min {_fmt_p(m['week_lo'])}, mjesečni min {sup}); "
                f"ne juriti cijenu pod otporom {res}. Ispod {sup} ideja ne vrijedi."
            )
        elif bias == "SELL":
            plan = (
                f"Prodaju tražiti na korekciji prema otporu (tjedni max {_fmt_p(m['week_hi'])}, mjesečni max {res}); "
                f"cilj prema mjesečnom minimumu {sup}. Iznad {res} ideja ne vrijedi."
            )
        else:
            plan = f"Bez smjera: raspon ovog mjeseca {sup} – {res}; čekati jasniji fundament ili probijanje."
    ccys = currencies(inst)
    ev = [e for e in events if e["ccy"] in ccys]
    risk = []
    if any(e["central_bank"] for e in ev):
        risk.append(
            "Ovaj tjedan odluka središnje banke za "
            + ", ".join(sorted({CB_NAME.get(e["ccy"], e["ccy"]) for e in ev if e["central_bank"]}))
            + ": manji lot, obavezan SL."
        )
    elif ev:
        risk.append(f"{len(ev)} važnih objava za {'/'.join(ccys)} ovaj tjedan: bez ulaza ±15 min oko objave.")
    if a["confidence"] == "niska":
        risk.append("Pouzdanost ocjene je niska (malo izvora).")
    return {
        "symbol": inst.symbol,
        "name": inst.name,
        "asset_class": inst.asset_class,
        "bias": bias,
        "bias_hr": BIAS_HR[bias],
        "rec": a["rec"],
        "score": total,
        "confidence": a["confidence"],
        "components": " · ".join(parts) if parts else "nema podataka",
        "headline": head,
        "why": why,
        "price": m["price"] if m else a["price"],
        "as_of": m["as_of"] if m else None,
        "week_chg": m["week_chg"] if m else None,
        "levels": levels,
        "plan": plan,
        "risk": risk,
        "events": ev[:4],
        "price_source": m["src"] if m else None,
    }


def rank(cards: list[dict], ms: dict[str, dict], horizon: str) -> list[dict]:
    """Elements with a clear BUY/SELL bias, ordered for the horizon. Never fills the list with neutral ones."""
    vols = sorted(m["vol"] for m in ms.values() if m.get("vol"))
    out = []
    for c in cards:
        m = ms.get(c["symbol"])
        if c["bias"] == "NEUTRAL" or c["score"] is None or m is None:
            continue
        s = abs(c["score"])
        sign = 1 if c["bias"] == "BUY" else -1
        why_rank = ""
        if horizon == "intraday":
            if c["asset_class"] in ("stock", "etf"):
                continue
            pct = (sum(v <= (m["vol"] or 0) for v in vols) / len(vols)) if vols and m["vol"] else 0.5
            s *= 0.5 + pct
            s += 0.3 if c["events"] else 0.0
            why_rank = f"dnevni raspon ≈ {(m['vol'] or 0) * 100:.2f} %".replace(".", ",") + (
                " · ima objavu ovaj tjedan" if c["events"] else ""
            )
        elif horizon == "swing":
            mo = m["mom20"]
            if mo is not None:
                s += 0.5 if np.sign(mo) == sign else -0.5
            why_rank = (
                f"trend 20 dana {_pct(mo)} "
                + ("(slaže se sa smjerom)" if mo is not None and np.sign(mo) == sign else "(protiv smjera)")
                if mo is not None
                else "trend 20 dana: nema podataka"
            )
        else:  # invest: long only, real assets
            if c["bias"] != "BUY" or c["asset_class"] == "fx":
                continue
            mo = m["mom126"]
            if mo is not None:
                s += 0.5 if mo > 0 else -0.5
            why_rank = f"trend 6 mjeseci {_pct(mo)}" if mo is not None else "trend 6 mjeseci: nema podataka"
        out.append({**c, "rank_score": round(float(s), 3), "rank_why": why_rank})
    out.sort(key=lambda x: -x["rank_score"])
    return out[:6]


def last_week(ms: dict[str, dict], macro: dict) -> list[str]:
    lines = []
    moves = sorted(((s, m["week_chg"]) for s, m in ms.items() if m.get("week_chg") is not None), key=lambda x: x[1])
    if moves:
        up = [f"{s} {_pct(v)}" for s, v in reversed(moves[-3:]) if v > 0]
        dn = [f"{s} {_pct(v)}" for s, v in moves[:3] if v < 0]
        if up:
            lines.append("Najjači: " + ", ".join(up))
        if dn:
            lines.append("Najslabiji: " + ", ".join(dn))
    ser = macro.get("series") or {}
    for sid in ("DFF", "ECBDFR", "DGS10", "DTWEXBGS", "DCOILWTICO", "VIXCLS"):
        x = ser.get(sid)
        if not x:
            continue
        lab, unit = N.FRED_LABELS[sid]
        ch = x["chg20"]
        if unit in ("%", "pp"):
            ch_s = f"{ch * 100:+.0f} bp"
        else:
            base = x["last"] - ch
            ch_s = f"{(ch / base * 100) if base else 0:+.1f} %".replace(".", ",")
        val = f"{x['last']:.2f}".replace(".", ",")
        lines.append(
            f"{lab}: {val}{(' ' + unit) if unit and unit != 'pp' else ''} ({ch_s} u 20 dana, FRED {x['date']})"
        )
    return lines


_LOCKS: dict[str, threading.Lock] = {}


def _lock(key: str) -> threading.Lock:
    return _LOCKS.setdefault(key, threading.Lock())


def brief(db: Session, user: User, horizon: str = "swing", symbol: str | None = None) -> dict:
    horizon = horizon if horizon in HORIZONS else "swing"
    key = f"weekly_brief:{user.id}"
    now = datetime.now(UTC)
    cached = state.get(key)
    base: dict[str, Any] | None = None
    if cached and cached.get("at") and datetime.fromisoformat(cached["at"]) > now - timedelta(seconds=CACHE_S):
        base = cached
    if base is None:
        with _lock(key):  # the screen asks for the brief twice at once: compute it once, the other request waits
            cached = state.get(key)
            if cached and cached.get("at") and datetime.fromisoformat(cached["at"]) > now - timedelta(seconds=CACHE_S):
                base = cached
            else:
                macro = N.macro_inputs(fetch=False)
                insts = list(db.scalars(select(Instrument).where(Instrument.in_watchlist.is_(True))))
                events = calendar_week(db, now)
                cards: list[dict] = []
                ms: dict[str, dict] = {}
                for inst in insts:
                    d = _daily(db, inst, fetch=False)
                    m = metrics(d) if d else None
                    if m:
                        ms[inst.symbol] = m
                    cards.append(element_card(inst, N.assess(db, user, inst, macro, fetch=False), m, events))
                cbs = sorted({CB_NAME.get(e["ccy"], e["ccy"]) for e in events if e["central_bank"]})
                base = {
                    "at": now.isoformat(),
                    "cards": cards,
                    "metrics": ms,
                    "events": events,
                    "last_week": last_week(ms, macro),
                    "warning": (
                        f"Tjedan središnjih banaka ({', '.join(cbs)}): bez ulaza ±15 min oko objava, ulaz tek nakon "
                        "potvrde strukture."
                        if cbs
                        else ("Važne objave ovaj tjedan: bez ulaza ±15 min oko njih." if events else None)
                    ),
                }
                state.put(key, base)
    week_start = now.astimezone(CET).date() - timedelta(days=now.astimezone(CET).weekday())
    sel = None
    if symbol:
        sel = next((c for c in base["cards"] if c["symbol"] == symbol.upper()), None)
        if sel is None:
            inst = db.get(Instrument, symbol.upper())
            if inst is not None:
                d = _daily(db, inst)
                sel = element_card(inst, N.assess(db, user, inst), metrics(d) if d else None, base["events"])
    return {
        "generated_at": base["at"],
        "week": {"from": week_start.isoformat(), "to": (week_start + timedelta(days=4)).isoformat()},
        "horizon": horizon,
        "horizon_hr": HORIZON_HR[horizon],
        "horizons": HORIZON_HR,
        "selected": sel,
        "focus": rank(base["cards"], base["metrics"], horizon),
        "last_week": base["last_week"],
        "calendar": base["events"],
        "warning": base["warning"],
        "n_elements": len(base["cards"]),
        "n_with_prices": len(base["metrics"]),
        "note": NOTE,
    }
