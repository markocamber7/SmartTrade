"""Presjek tržišta: a weekly note in the style of a trading desk, built only from the app's own data.

Sections: the dollar and rates (FRED), the week (high-impact calendar + market holidays), elements in focus with a clear
BUY / SELL bias (W/D/H4/H1 bias of real candles, checked against the fundamentals/news score), the zone to look for an
entry (nearest open H4/D FVG on the right side of price), targets (liquidity: previous day/week, weekly/monthly
extremes) and the level where the idea fails, elements to avoid, oil, and the entry rule.
Nothing is invented: a missing source reads "nema podataka". Descriptive, not a backtested strategy (NEPOTVRĐENO).
One snapshot per ISO week is kept (cache volume, else app state), so earlier weeks stay readable.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import state
from app.models import Instrument, User
from app.services import news_desk as N
from app.services import weekly_brief as W

FOCUS_CLASSES = ("fx", "metal", "index")
MAX_FOCUS = 5
MONTHS = (
    "siječnja",
    "veljače",
    "ožujka",
    "travnja",
    "svibnja",
    "lipnja",
    "srpnja",
    "kolovoza",
    "rujna",
    "listopada",
    "studenoga",
    "prosinca",
)
# fixed-date market holidays (FX trades thinly; most stock and futures exchanges are shut or close early)
HOLIDAYS = {
    (12, 24): "Badnjak – skraćeno trgovanje, tanka likvidnost",
    (12, 25): "Božić – tržišta praktično stoje",
    (12, 26): "Sveti Stjepan / Boxing Day – London i Europa zatvoreni",
    (12, 31): "Stara godina – skraćeno trgovanje",
    (1, 1): "Nova godina – tržišta zatvorena",
}
FLAG = {
    "XAUUSD": "🥇",
    "XAGUSD": "🥈",
    "EURUSD": "🇪🇺",
    "GBPUSD": "🇬🇧",
    "AUDUSD": "🇦🇺",
    "NZDUSD": "🇳🇿",
    "USDCHF": "🇨🇭",
    "USDJPY": "🇯🇵",
    "USDCAD": "🇨🇦",
    "EURGBP": "🇪🇺",
    "EURJPY": "🇪🇺",
    "GBPJPY": "🇬🇧",
}
RULE = (
    "Ulaz tek kad cijena dođe u zonu i pokaže reakciju (CISD, iFVG ili CHoCH na nižem timeframeu, vidi Agentski stol). "
    "Ne juriti cijenu, posebno ne pred važne objave. Pazi na rizik i lot."
)
NOTE = "Informativno, nije financijski savjet."


# ---------------------------------------------------------------- week and storage


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def this_week(today: date | None = None) -> date:
    """Monday of the trading week the note is about; on Saturday and Sunday that is the coming week."""
    today = today or datetime.now(UTC).astimezone(W.CET).date()
    return week_start(today) + timedelta(days=7 if today.weekday() >= 5 else 0)


def week_key(monday: date) -> str:
    y, w, _ = monday.isocalendar()
    return f"{y}-W{w:02d}"


def week_title(monday: date) -> str:
    fri = monday + timedelta(days=4)
    if monday.month == fri.month:
        span = f"{monday.day}.–{fri.day}. {MONTHS[fri.month - 1]}"
    else:
        span = f"{monday.day}. {MONTHS[monday.month - 1]} – {fri.day}. {MONTHS[fri.month - 1]}"
    return f"PRESJEK TRŽIŠTA | {span}"


def _dir() -> Path | None:
    d = os.environ.get("SMARTTRADE_CACHE_DIR")
    return Path(d) / "presjek" if d else None


def save(doc: dict) -> None:
    d = _dir()
    if d is not None:
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{doc['key']}.json").write_text(json.dumps(doc, ensure_ascii=False))
    idx = [k for k in (state.get("presjek:index") or []) if k != doc["key"]]
    state.put("presjek:index", sorted([*idx, doc["key"]], reverse=True)[:104])
    state.put(f"presjek:{doc['key']}", doc)


def load(key: str) -> dict | None:
    d = _dir()
    if d is not None and (d / f"{key}.json").exists():
        try:
            return json.loads((d / f"{key}.json").read_text())
        except (OSError, ValueError):
            return None
    return state.get(f"presjek:{key}")


def weeks() -> list[str]:
    d = _dir()
    keys = set(state.get("presjek:index") or [])
    if d is not None and d.exists():
        keys |= {p.stem for p in d.glob("*.json")}
    return sorted(keys, reverse=True)


# ---------------------------------------------------------------- sections


def _bp(x: float) -> str:
    return f"{x * 100:+.0f} bp"


def _num(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def usd_section(macro: dict) -> dict:
    """The dollar and rates from FRED: direction of the broad dollar, yields, policy rates (text + figures)."""
    s = macro.get("series") or {}
    if not s:
        return {
            "tone": 0,
            "head": "Makro (FRED) još nije pročitan.",
            "text": "Makro (FRED) još nije pročitan: nema podataka o dolaru i prinosima.",
            "facts": [],
            "kpis": [],
            "as_of": None,
        }
    facts, tone, kpis = [], 0, []
    dx = s.get("DTWEXBGS")
    if dx:
        base = dx["last"] - dx["chg20"]
        pct = dx["chg20"] / base if base else 0.0
        tone += 1 if pct > 0.005 else -1 if pct < -0.005 else 0
        facts.append(f"široki indeks dolara {pct * 100:+.1f} % u 20 dana".replace(".", ","))
        kpis.append(
            {"label": "Dolar (širok)", "value": _num(dx["last"], 1), "chg": f"{pct * 100:+.1f} %".replace(".", ",")}
        )
    d2 = s.get("DGS2")
    if d2:
        tone += 1 if d2["chg20"] > 0.1 else -1 if d2["chg20"] < -0.1 else 0
        facts.append(f"2-g. prinos SAD {_num(d2['last'])} % ({_bp(d2['chg20'])} u 20 dana)")
    for sid, lab in (("DGS2", "US 2Y"), ("DGS10", "US 10Y"), ("DFF", "Fed stopa"), ("ECBDFR", "ECB stopa")):
        x = s.get(sid)
        if x:
            kpis.append({"label": lab, "value": f"{_num(x['last'])} %", "chg": _bp(x["chg20"])})
    if s.get("DGS10"):
        facts.append(f"US10Y {_num(s['DGS10']['last'])} %")
    if s.get("DFF"):
        facts.append(f"Fed stopa {_num(s['DFF']['last'])} %")
    if s.get("ECBDFR"):
        facts.append(f"ECB depozitna {_num(s['ECBDFR']['last'])} %")
    if s.get("VIXCLS"):
        v = s["VIXCLS"]
        facts.append(f"VIX {_num(v['last'], 1)}")
        kpis.append({"label": "VIX", "value": _num(v["last"], 1), "chg": f"{v['chg20']:+.1f}".replace(".", ",")})
    if tone > 0:
        head = "USD jača – dolar raste, a kratki prinosi SAD-a idu gore (tržište računa na strožiji Fed)."
    elif tone < 0:
        head = "USD slabi – dolar pada, a kratki prinosi SAD-a idu dolje (tržište računa na blaži Fed)."
    else:
        head = "USD bez jasnog smjera – dolar i prinosi stoje približno na mjestu."
    dates = sorted({x["date"] for x in s.values() if isinstance(x, dict) and x.get("date")})
    src = f" (FRED, zadnji podatak {dates[-1]})" if dates else " (FRED)"
    return {
        "tone": tone,
        "head": head,
        "text": head + " " + ", ".join(facts) + src + "." if facts else head,
        "facts": facts,
        "kpis": kpis,
        "as_of": dates[-1] if dates else None,
    }


def week_section(events: list[dict], monday: date) -> dict:
    days = [monday + timedelta(days=i) for i in range(5)]
    hol = [
        f"{W.DAYS_HR[d.weekday()]} {d.day}.{d.month}. {HOLIDAYS[(d.month, d.day)]}"
        for d in days
        if (d.month, d.day) in HOLIDAYS
    ]
    main = []
    for e in events:
        if e.get("is_demo"):
            continue
        dd = date.fromisoformat(e["date"])
        main.append(f"{e['day'].upper()} {dd.day}.{dd.month}. u {e['hhmm']} – {e['ccy']} {e['title']}".strip())
    agenda = [
        {
            "date": d.isoformat(),
            "day": W.DAYS_HR[d.weekday()],
            "time": "",
            "ccy": "",
            "title": HOLIDAYS[(d.month, d.day)],
            "kind": "holiday",
        }
        for d in days
        if (d.month, d.day) in HOLIDAYS
    ]
    agenda += [
        {
            "date": e["date"],
            "day": e["day"],
            "time": e["hhmm"],
            "ccy": e["ccy"],
            "title": e["title"],
            "kind": "cb" if e.get("central_bank") else "event",
        }
        for e in events
        if not e.get("is_demo")
    ]
    agenda.sort(key=lambda x: (x["date"], x["time"]))
    cbs = sorted({W.CB_NAME.get(e["ccy"], e["ccy"]) for e in events if e.get("central_bank") and not e.get("is_demo")})
    head = (
        "Praznični tjedan – tanka likvidnost, moguće nagle oscilacije."
        if hol
        else (
            f"Tjedan središnjih banaka ({', '.join(cbs)}) – oprez oko odluka."
            if cbs
            else (
                "Tjedan s važnim objavama."
                if main
                else "Kalendar visokog utjecaja za ovaj tjedan je prazan ili nije pročitan."
            )
        )
    )
    return {"head": head, "holidays": hol, "events": main[:8], "agenda": agenda[:14]}


def _fvg_zone(candles: list, price: float, d: int) -> dict | None:
    """Nearest open FVG on the side of price where a trade in direction d would be entered (above for a sell)."""
    from app.services.bias_context import fvgs

    best = None
    for g in fvgs(candles):
        if g["dir"] != d:
            continue
        inside = g["bottom"] <= price <= g["top"]
        ahead = g["bottom"] > price if d < 0 else g["top"] < price
        if not (inside or ahead):
            continue
        dist = 0.0 if inside else (g["bottom"] - price if d < 0 else price - g["top"])
        if best is None or dist < best[0]:
            best = (dist, g)
    return best[1] if best else None


def _targets(price: float, d: int, levels: dict[str, float], atr: float | None) -> list[tuple[str, float]]:
    side = [(k, v) for k, v in levels.items() if (v < price if d < 0 else v > price)]
    side.sort(key=lambda kv: -kv[1] if d < 0 else kv[1])
    out: list[tuple[str, float]] = []
    gap = (atr or 0) * 0.3
    for k, v in side:
        if not out or abs(v - out[-1][1]) > gap:
            out.append((k, v))
        if len(out) == 2:
            break
    return out


LEVEL_HR = {
    "PDL": "min prethodnog dana",
    "PDH": "max prethodnog dana",
    "PWL": "min prošlog tjedna",
    "PWH": "max prošlog tjedna",
    "week_lo": "tjedni min",
    "week_hi": "tjedni max",
    "month_lo": "mjesečni min",
    "month_hi": "mjesečni max",
}


def pair_card(db: Session, inst: Instrument, card: dict, m: dict | None) -> dict | None:
    """BUY / SELL bias of one element with zone, targets and invalidation; None when there are no real candles."""
    from app.services.analysis import atr, liquidity_levels, series_for
    from app.services.bias_context import context
    from app.services.bias_context import overall as bias_overall

    ctx = context(db, inst.symbol, "long", None)
    d, up, down, known = bias_overall(ctx["rows"])
    ser = series_for(db, inst.symbol)
    if not ser.get("D") or not ser.get("H4"):
        return None
    price = float(ser["H4"][-1].close)
    fund = {"BUY": 1, "SELL": -1}.get(card["bias"], 0)
    out: dict[str, Any] = {
        "symbol": inst.symbol,
        "name": inst.name,
        "flag": FLAG.get(inst.symbol, "📈" if inst.asset_class == "index" else "•"),
        "dir": d,
        "tf_agree": max(up, down),
        "tf_known": known,
        "fund_dir": fund,
        "price": price,
        "week_chg": m["week_chg"] if m else None,
        "reason": (card.get("why") or [card["headline"]])[0],
    }
    if not d or max(up, down) < 3:
        out["avoid"] = f"bias nije jasan ({up} bullish, {down} bearish od {known} TF)"
        return out
    if fund and fund != d:
        out["avoid"] = "tehnika i fundamenti se ne slažu"
        return out
    zone = _fvg_zone(ser["H4"], price, d) or _fvg_zone(ser["D"], price, d)
    levels = {k: float(v) for k, v in liquidity_levels(ser["D"]).items()}
    if m:
        levels |= {
            "week_lo": m["week_lo"],
            "week_hi": m["week_hi"],
            "month_lo": m["month_lo"],
            "month_hi": m["month_hi"],
        }
    tg = _targets(price, d, levels, atr(ser["D"]))
    if zone:
        out["zone"] = [zone["bottom"], zone["top"]]
        inval = zone["top"] if d < 0 else zone["bottom"]
    else:
        inval = levels.get("PWH" if d < 0 else "PWL")
    out["targets"] = [{"label": LEVEL_HR.get(k, k), "price": v} for k, v in tg]
    out["invalidation"] = inval
    out["score"] = max(up, down) + (1 if fund == d else 0) + (0.5 if zone else 0)
    return out


def card_text(p: dict) -> dict:
    """Lines as they appear on the screen, e.g. '🇪🇺 EURUSD – SELL bias'."""
    f = W._fmt_p
    side = "SELL" if p["dir"] < 0 else "BUY"
    lines = [p["reason"].rstrip(".") + "."] if p.get("reason") else []
    tf = f"{p['tf_agree']}/{p['tf_known']} timeframea {'bearish' if p['dir'] < 0 else 'bullish'}"
    tf += ", fundamenti se slažu" if p["fund_dir"] == p["dir"] else ", fundamenti neutralni"
    lines.append(tf + ".")
    word = "prodaju" if side == "SELL" else "kupnju"
    tgt = " / ".join(f(t["price"]) for t in p.get("targets", []))
    if p.get("zone"):
        z = f"Zona za {word} {f(p['zone'][0])}–{f(p['zone'][1])}"
        lines.append(z + (f", ciljevi {tgt}." if tgt else ", ciljevi: nema likvidnosti na toj strani."))
    else:
        lines.append(
            f"Nema otvorene zone (FVG) – ne juriti cijenu; ciljevi {tgt}."
            if tgt
            else "Nema otvorene zone (FVG) ni cilja – čekati."
        )
    if p.get("invalidation") is not None:
        lines.append(
            f"{'Iznad' if side == 'SELL' else 'Ispod'} {f(p['invalidation'])} na dnevnom zatvaranju ideja pada."
        )
    return {
        "head": f"{p['flag']} {p['symbol']} – {side} bias",
        "lines": lines,
        "side": side,
        "why": p.get("reason") or "",
        "tf_s": tf,
        "zone_s": f"{f(p['zone'][0])} – {f(p['zone'][1])}" if p.get("zone") else None,
        "targets_s": [f"{f(t['price'])} ({t['label']})" for t in p.get("targets", [])],
        "inval_s": None
        if p.get("invalidation") is None
        else f"D zatvaranje {'iznad' if side == 'SELL' else 'ispod'} {f(p['invalidation'])}",
    }


def build(db: Session, user: User | None = None, today: date | None = None) -> dict:
    user = user or db.scalars(select(User).order_by(User.id)).first()
    if user is None:
        raise ValueError("nema korisnika")
    monday = this_week(today)
    macro = N.macro_inputs(fetch=False)
    events = W.calendar_week(db, datetime.combine(monday, datetime.min.time(), tzinfo=W.CET))
    focus, avoid = [], []
    for inst in db.scalars(select(Instrument).where(Instrument.in_watchlist.is_(True))):
        if inst.asset_class not in FOCUS_CLASSES:
            continue
        dd = W._daily(db, inst, fetch=False)
        if dd is None or not dd["ohlc"]:
            continue  # no real candles: never a DEMO idea
        m = W.metrics(dd)
        card = W.element_card(inst, N.assess(db, user, inst, macro, fetch=False), m, events)
        p = pair_card(db, inst, card, m)
        if p is None:
            continue
        if p.get("avoid"):
            avoid.append({"symbol": p["symbol"], "flag": p["flag"], "why": p["avoid"]})
        else:
            focus.append({**p, **card_text(p)})
    focus.sort(key=lambda x: -x["score"])
    oil = oil_kpi = None
    s = (macro.get("series") or {}).get("DCOILWTICO")
    if s:
        base = s["last"] - s["chg20"]
        pct = s["chg20"] / base * 100 if base else 0.0
        sign = "+" if pct >= 0 else "−"
        oil = f"🛢 Nafta WTI {_num(s['last'])} $ ({sign}{_num(abs(pct), 1)} % u 20 dana, FRED {s['date']})"
        oil_kpi = {"label": "Nafta WTI", "value": f"{_num(s['last'])} $", "chg": f"{sign}{_num(abs(pct), 1)} %"}
    return {
        "v": VERSION,
        "key": week_key(monday),
        "title": week_title(monday),
        "from": monday.isoformat(),
        "to": (monday + timedelta(days=4)).isoformat(),
        "generated_at": datetime.now(UTC).isoformat(),
        "usd": usd_section(macro),
        "week": week_section(events, monday),
        "focus": focus[:MAX_FOCUS],
        "avoid": avoid[:4],
        "oil": oil,
        "oil_kpi": oil_kpi,
        "rule": RULE,
        "note": NOTE,
    }


VERSION = 2  # stored notes of this week older than this are rebuilt (new fields for the screen)


def current(db: Session, refresh: bool = False) -> dict:
    key = week_key(this_week())
    doc = None if refresh else load(key)
    if doc is not None and doc.get("v", 1) < VERSION:
        doc = None
    if doc is None:
        doc = build(db)
        save(doc)
    return doc


def job(db: Session) -> dict:
    """Worker: write this week's note when it is missing, and rewrite it once on Monday morning (fresh calendar)."""
    now = datetime.now(UTC)
    doc = load(week_key(this_week()))
    local = now.astimezone(W.CET)
    monday_morning = datetime.combine(week_start(local.date()), datetime.min.time(), tzinfo=W.CET) + timedelta(hours=6)
    stale = doc is not None and local.weekday() < 5 and local >= monday_morning
    stale = stale and datetime.fromisoformat(doc["generated_at"]) < monday_morning
    doc = current(db, refresh=stale)
    return {"week": doc["key"], "focus": [x["symbol"] for x in doc["focus"]]}
