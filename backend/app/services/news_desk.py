"""Vijesti desk: recommendations from news and fundamentals only (no technical analysis).

Per instrument three components, each -2..+2 (None = no data):
- macro: FRED public series (2-year Treasury yield, 10-year real yield; 20-observation change) per asset class;
- micro: the stored fundamentals scan (stocks / ETFs);
- news: deterministic keyword sentiment of linked news, weighted by freshness (half-life ~33 h) and source reliability.
Total = weighted mean of the available components (weights editable by the user). Recommendation:
KUPI / ULOŽI (≥ +0.75), PRODAJ / IZBJEGAVAJ (≤ −0.75), DRŽI, or NEMA (no component available).
Every recommendation is NEPOTVRĐENO until the paper record shows an edge over the benchmark (see evaluate()).
Nothing here invents data: no source → "nema podataka".
"""

from __future__ import annotations

import csv
import io
import math
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import state
from app.models import Instrument, NewsItem, NewsRecommendation, NotificationLog, ScanResult, User
from app.services import sizing as SZ
from app.services.market import get_series, instrument_view

DEFAULT_WEIGHTS = {"macro": 0.25, "micro": 0.3, "news": 0.25, "cot": 0.2}
BUY_T, SELL_T = 0.75, -0.75
HORIZONS = (1, 5, 20)
BENCH = "SPY"
PUSH_PER_DAY = 5
HALF_LIFE_H = 33.0

RELIABILITY = {
    "ecb": 1.0,
    "federal reserve": 1.0,
    "fed": 1.0,
    "bank of england": 1.0,
    "sec": 1.0,
    "edgar": 1.0,
    "reuters": 0.9,
    "forexfactory": 0.9,
    "calendar": 0.9,
    "finnhub": 0.7,
    "newsapi": 0.6,
    "demo": 0.3,
}
POS = [
    "beat",
    "beats",
    "record",
    "upgrade",
    "raises guidance",
    "raised guidance",
    "growth",
    "surge",
    "rally",
    "strong",
    "profit rises",
    "buyback",
    "dividend increase",
    "approval",
    "approved",
    "inflow",
    "inflows",
    "expands",
    "rast",
    "rekord",
    "snažn",
    "priljev",
    "odobren",
]
NEG = [
    "miss",
    "misses",
    "downgrade",
    "cuts guidance",
    "lawsuit",
    "probe",
    "investigation",
    "recall",
    "fraud",
    "fall",
    "falls",
    "plunge",
    "slump",
    "weak",
    "loss widens",
    "layoffs",
    "default",
    "outflow",
    "outflows",
    "ban",
    "hack",
    "pad",
    "gubitak",
    "istraga",
    "tužba",
    "slab",
    "odljev",
]
HAWK = [
    "rate hike",
    "raises rates",
    "hawkish",
    "higher for longer",
    "inflation rises",
    "inflation accelerates",
    "tighten",
]
DOVE = [
    "rate cut",
    "cuts rates",
    "dovish",
    "easing",
    "inflation slows",
    "inflation eases",
    "stimulus",
    "spuštanje kamata",
]
CCY_WORDS = {
    "USD": ["fed", "fomc", "powell", "u.s.", "united states", "dollar", "treasury"],
    "EUR": ["ecb", "lagarde", "euro", "eurozone", "euro area"],
    "GBP": ["bank of england", "boe", "sterling", "pound", "uk "],
    "JPY": ["boj", "bank of japan", "yen"],
}


# ------------------------------------------------------------------ pure, tested functions
def reliability(source: str) -> float:
    s = source.lower()
    for k, v in RELIABILITY.items():
        if k in s:
            return v
    return 0.6


def _has(text: str, words: list[str]) -> int:
    return sum(1 for w in words if re.search(rf"(?<![a-zčćšđž]){re.escape(w)}", text))


def sentiment(title: str, summary: str, asset_class: str, symbol: str) -> float:
    """-1..+1 for the instrument. For currencies: hawkish news about the base currency is positive, about the quote
    currency negative (and the opposite for dovish news). Gold reacts to USD policy like a quote currency."""
    t = f" {title} {summary} ".lower()
    if asset_class in ("fx", "metal") and len(symbol) == 6:
        base, quote = symbol[:3], symbol[3:]
        hawk, dove = _has(t, HAWK), _has(t, DOVE)
        if hawk == dove:
            return 0.0
        sign = 1 if hawk > dove else -1
        if any(w in t for w in CCY_WORDS.get(base, [])):
            return float(sign)
        if any(w in t for w in CCY_WORDS.get(quote, [])):
            return float(-sign)
        return 0.0
    p, n = _has(t, POS), _has(t, NEG)
    if p == n:
        return 0.0
    return float(np.clip((p - n) / max(p + n, 1), -1, 1))


CCY_NAME = {"USD": "dolar", "EUR": "euro", "GBP": "funta", "JPY": "jen"}


def explain(title: str, summary: str, asset_class: str, symbol: str) -> str:
    """One plain-language sentence: what this headline usually means for the instrument and why.
    Built from the same keyword rules as `sentiment`, so it never claims more than the score does."""
    t = f" {title} {summary} ".lower()
    if asset_class in ("fx", "metal") and len(symbol) == 6:
        base, quote = symbol[:3], symbol[3:]
        hawk, dove = _has(t, HAWK), _has(t, DOVE)
        if hawk == dove:
            return f"Ne vidim jasan znak o kamatama, pa ova vijest sama po sebi ne pomiče {symbol} ni gore ni dolje."
        tight = hawk > dove
        policy = "strože (više kamate ili dulje visoke)" if tight else "blaže (niže kamate)"
        for ccy, sign in ((base, 1), (quote, -1)):
            if any(w in t for w in CCY_WORDS.get(ccy, [])):
                name = CCY_NAME.get(ccy, ccy)
                ccy_dir = "jači" if tight else "slabiji"
                up = (1 if tight else -1) * sign > 0
                what = "zlato" if asset_class == "metal" else symbol
                return (
                    f"Vijest zvuči {policy} za {ccy} → obično {ccy_dir} {name} → {what} češće ide "
                    f"{'GORE' if up else 'DOLJE'}."
                )
        return f"Vijest spominje kamate, ali ne valutu iz para {symbol}, pa je utjecaj nejasan."
    p, n = _has(t, POS), _has(t, NEG)
    if p == n:
        return f"Vijest je neutralnog tona za {symbol} — sama po sebi ne govori kamo će cijena."
    up = p > n
    why = (
        "dobre vijesti (rast, odobrenje, priljev, bolji rezultat)"
        if up
        else "loše vijesti (pad, gubitak, istraga, odljev)"
    )
    return f"Zvuči kao {why} → to obično gura {symbol} {'GORE' if up else 'DOLJE'}."


def freshness(age_hours: float) -> float:
    return math.exp(-max(age_hours, 0.0) * math.log(2) / HALF_LIFE_H)


def news_score(items: list[tuple[float, float, float]]) -> float | None:
    """items: (sentiment -1..1, age hours, reliability). Returns -2..2, None with fewer than 2 relevant items."""
    rel = [(s, freshness(a) * r) for s, a, r in items if s != 0.0]
    if len(rel) < 2:
        return None
    w = sum(x[1] for x in rel)
    if w <= 1e-9:
        return None
    return float(np.clip(2 * sum(s * wt for s, wt in rel) / w, -2, 2))


def combine(components: dict[str, float | None], weights: dict[str, float]) -> float | None:
    av = {k: v for k, v in components.items() if v is not None and weights.get(k, 0) > 0}
    if not av:
        return None
    tw = sum(weights[k] for k in av)
    return float(sum(v * weights[k] for k, v in av.items()) / tw)


def recommend(total: float | None) -> str:
    if total is None:
        return "NEMA"
    if total >= BUY_T:
        return "KUPI"
    if total <= SELL_T:
        return "PRODAJ"
    return "DRZI"


def confidence(components: dict[str, float | None], n_news: int) -> str:
    k = sum(v is not None for v in components.values())
    vals = [v for v in components.values() if v is not None]
    agree = len({np.sign(v) for v in vals if abs(v) >= 0.25}) <= 1
    if k >= 2 and n_news >= 5 and agree:
        return "visoka"
    if k >= 2 or n_news >= 3:
        return "srednja"
    return "niska"


def should_push(prev: NewsRecommendation | None, rec: str, score: float | None) -> bool:
    """Push only when the recommendation crosses a threshold or the score moves by ≥ 1 point."""
    if rec == "NEMA" or score is None:
        return False
    if prev is None:
        return rec in ("KUPI", "PRODAJ")
    if prev.rec != rec and rec in ("KUPI", "PRODAJ"):
        return True
    return prev.score is not None and abs(score - prev.score) >= 1.0


# ------------------------------------------------------------------ data
_FRED_KEY = "fred_macro"


FRED_SERIES = (
    "DGS2",
    "DFII10",
    "DTWEXBGS",
    "DFF",
    "DGS10",
    "T10Y2Y",
    "VIXCLS",
    "DCOILWTICO",
    "BAMLH0A0HYM2",
    "CPIAUCSL",
    "UNRATE",
    "ECBDFR",
)
MONTHLY = {"CPIAUCSL", "UNRATE"}
FRED_LABELS = {
    "DFF": ("Kamatna stopa Feda (efektivna)", "%"),
    "DGS2": ("Prinos 2-g. obveznice SAD", "%"),
    "DGS10": ("Prinos 10-g. obveznice SAD", "%"),
    "T10Y2Y": ("Krivulja prinosa (10 g. − 2 g.)", "pp"),
    "DFII10": ("Realni prinos 10 g. (TIPS)", "%"),
    "DTWEXBGS": ("Indeks dolara (široki)", ""),
    "VIXCLS": ("VIX (strah na burzi)", ""),
    "DCOILWTICO": ("Nafta WTI", "$"),
    "BAMLH0A0HYM2": ("Spread rizičnih obveznica (HY)", "%"),
    "CPIAUCSL": ("Inflacija SAD (CPI, godišnje)", "%"),
    "UNRATE": ("Nezaposlenost SAD", "%"),
    "ECBDFR": ("Kamatna stopa ECB-a (depozitna)", "%"),
}


def _fred_rows(c: httpx.Client, sid: str, api_key: str) -> list[tuple[str, float]]:
    """Observations of one FRED series: official API when a key is set, the public CSV otherwise."""
    if api_key:
        r = c.get(
            "https://api.stlouisfed.org/fred/series/observations",
            params={
                "series_id": sid,
                "api_key": api_key,
                "file_type": "json",
                "sort_order": "asc",
                "observation_start": (datetime.now(UTC) - timedelta(days=400)).date().isoformat(),
            },
        )
        r.raise_for_status()
        return [
            (o["date"], float(o["value"]))
            for o in r.json().get("observations", [])
            if o.get("value") not in (".", "", None)
        ]
    start = (datetime.now(UTC) - timedelta(days=500)).date().isoformat()  # a short file answers much faster
    last_exc: Exception | None = None
    for _attempt in range(2):
        try:
            r = c.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": sid, "cosd": start})
            r.raise_for_status()
            break
        except httpx.TimeoutException as exc:  # the public CSV is sometimes slow: one more try
            last_exc = exc
    else:
        raise last_exc or httpx.TimeoutException("FRED")
    return [(d, float(v)) for d, v in csv.reader(io.StringIO(r.text)) if d != "observation_date" and v not in (".", "")]


def macro_inputs(client: httpx.Client | None = None, fetch: bool = True) -> dict:
    """20-observation change of the 2y Treasury yield (DGS2), 10y real yield (DFII10) and broad dollar (DTWEXBGS)."""
    from app.core.config import get_settings

    cached = state.get(_FRED_KEY)
    if cached and cached.get("at") and datetime.fromisoformat(cached["at"]) > datetime.now(UTC) - timedelta(hours=12):
        return cached
    if not fetch:  # API requests never wait on the network; the worker refreshes FRED
        return cached or {"series": {}, "error": "FRED još nije pročitan (radnik osvježava svakih sat)"}
    key = get_settings().fred_api_key
    out: dict = {"at": datetime.now(UTC).isoformat(), "series": {}, "error": None, "via": "api" if key else "csv"}
    try:
        c = client or httpx.Client(timeout=httpx.Timeout(30, connect=10), headers={"User-Agent": "SmartTrade/1.0"})
        old = (cached or {}).get("series") or {}
        for sid in FRED_SERIES:
            try:
                rows = _fred_rows(c, sid, key)
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                msg = (str(exc).replace(key, "***") if key else str(exc))[:160]
                if sid in old:  # keep the last good value instead of losing the series
                    out["series"][sid] = old[sid]
                    out.setdefault("stale", []).append(sid)
                else:
                    out["error"] = f"FRED {sid}: {msg or type(exc).__name__}"
                continue
            if sid in MONTHLY and len(rows) > 13:
                last = rows[-1][1]
                val = (last / rows[-13][1] - 1) * 100 if sid == "CPIAUCSL" else last
                prev = (rows[-2][1] / rows[-14][1] - 1) * 100 if sid == "CPIAUCSL" else rows[-2][1]
                out["series"][sid] = {
                    "last": round(val, 3),
                    "chg20": round(val - prev, 3),
                    "date": rows[-1][0],
                    "monthly": True,
                }
            elif len(rows) > 21:
                out["series"][sid] = {"last": rows[-1][1], "chg20": rows[-1][1] - rows[-21][1], "date": rows[-1][0]}
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        out["error"] = str(exc).replace(key, "***")[:160] if key else str(exc)[:160]
    state.put(_FRED_KEY, out)
    return out


def macro_score(asset_class: str, symbol: str, m: dict) -> tuple[float | None, list[str]]:
    s = m.get("series", {})
    if "DGS2" not in s:
        return None, []
    d2 = s["DGS2"]["chg20"]
    usd = float(np.clip(d2 / 0.25, -2, 2))  # +25 bp in a month ≈ +1 for USD
    why = [f"FRED DGS2 (2-g. prinos SAD) {s['DGS2']['last']:.2f} %, promjena 20 dana {d2 * 100:+.0f} bp"]
    real = None
    if "DFII10" in s:
        real = s["DFII10"]["chg20"]
        why.append(f"FRED DFII10 (realni prinos 10 g.) promjena 20 dana {real * 100:+.0f} bp")
    if asset_class == "fx" and len(symbol) == 6:
        if symbol.endswith("USD"):
            return -usd, why
        if symbol.startswith("USD"):
            return usd, why
        return None, why
    if asset_class == "metal":
        parts = [-(real if real is not None else d2) / 0.25]
        if "DTWEXBGS" in s:  # broad dollar index: a stronger dollar is a headwind for gold and silver
            dx = s["DTWEXBGS"]
            pct = dx["chg20"] / (dx["last"] - dx["chg20"]) if dx["last"] != dx["chg20"] else 0.0
            parts.append(-pct / 0.02)
            why.append(f"FRED DTWEXBGS (dolar): promjena 20 dana {pct * 100:+.1f} %")
        return float(np.clip(sum(parts) / len(parts), -2, 2)), why
    if asset_class in ("stock", "etf", "index"):
        return float(np.clip(-d2 / 0.5, -1, 1)), why  # rising short rates are a headwind, capped at ±1
    if asset_class == "crypto":
        return float(np.clip(-d2 / 0.5, -1, 1)), why
    return None, why


def micro_score(db: Session, symbol: str) -> tuple[float | None, list[str], bool]:
    """Crypto: CoinGecko size/liquidity/dilution. Stocks: SEC XBRL facts, otherwise the stored fundamentals scan."""
    from app.services import crypto_fund, sec_facts

    if symbol.upper().endswith("USDT"):
        sc_c, why_c = crypto_fund.for_symbol(symbol)
        return sc_c, why_c, False
    sec = sec_facts.facts_for(symbol, fetch=False)
    sc_sec, why_sec = sec_facts.score(sec)
    if sc_sec is not None:
        return sc_sec, why_sec, False
    row = db.scalars(
        select(ScanResult).where(ScanResult.symbol == symbol).order_by(ScanResult.created_at.desc()).limit(1)
    ).first()
    if row is None or row.fundamental_score is None or row.is_demo:
        return None, [], False  # a scan of DEMO prices is not a fundamental: show "nema podataka" instead
    sc = float(np.clip((row.fundamental_score - 50) / 20, -2, 2))
    return sc, list((row.payload.get("fundamental") or {}).get("why") or []), False


def linked_news(db: Session, inst: Instrument, days: int = 7) -> list[NewsItem]:
    from app.services.linking import is_linked

    since = datetime.now(UTC) - timedelta(days=days)
    rows = db.scalars(
        select(NewsItem).where(NewsItem.published_at >= since).order_by(NewsItem.published_at.desc()).limit(600)
    ).all()
    return [
        n
        for n in rows
        if is_linked(
            n.symbols, n.kind, n.impact, f"{n.title} {n.summary or ''}", inst.symbol, inst.asset_class, inst.name
        )
    ]


def weights_for(user: User) -> dict[str, float]:
    w = {**DEFAULT_WEIGHTS, **(user.news_weights or {})}
    return {k: float(max(0.0, min(1.0, w[k]))) for k in DEFAULT_WEIGHTS}


def assess(db: Session, user: User, inst: Instrument, macro: dict | None = None) -> dict:
    macro = macro if macro is not None else macro_inputs(fetch=False)
    now = datetime.now(UTC)
    news = linked_news(db, inst)
    scored: list[dict[str, Any]] = []
    for n in news:
        pub = n.published_at if n.published_at.tzinfo else n.published_at.replace(tzinfo=UTC)
        s = sentiment(n.title, n.summary or "", inst.asset_class, inst.symbol)
        age = (now - pub).total_seconds() / 3600
        scored.append({"item": n, "s": s, "age": age, "rel": reliability(n.source)})
    ns = news_score([(x["s"], x["age"], x["rel"]) for x in scored])
    ms, mwhy = macro_score(inst.asset_class, inst.symbol, macro)
    mi, miwhy, mi_demo = micro_score(db, inst.symbol)
    from app.services import cot as COT

    cs, cwhy = COT.for_symbol(inst.symbol)
    comps = {"macro": ms, "micro": mi, "news": ns, "cot": cs}
    w = weights_for(user)
    total = combine(comps, w)
    rec = recommend(total)
    conf = confidence(comps, sum(1 for x in scored if x["s"] != 0))
    # reasons with sources: strongest news contributions first, then macro/micro facts
    top = sorted((x for x in scored if x["s"] != 0), key=lambda x: -abs(x["s"]) * freshness(x["age"]) * x["rel"])[:3]
    reasons = [
        {
            "tone": "good" if x["s"] > 0 else "bad",
            "text": x["item"].title,
            "source": x["item"].source,
            "url": x["item"].url,
            "time": x["item"].published_at.isoformat(),
        }
        for x in top
    ]
    for t in mwhy[:1]:
        reasons.append(
            {
                "tone": "info",
                "text": t,
                "source": "FRED",
                "url": "https://fred.stlouisfed.org/",
                "time": macro.get("at"),
            }
        )
    for t in cwhy[:1]:
        reasons.append(
            {
                "tone": "good" if (cs or 0) > 0 else "bad" if (cs or 0) < 0 else "info",
                "text": t,
                "source": "CFTC COT",
                "url": "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm",
                "time": None,
            }
        )
    for t in miwhy[:2]:
        reasons.append(
            {"tone": "info", "text": t, "source": "DEMO" if mi_demo else "fundamenti", "url": None, "time": None}
        )
    reasons = reasons[:3] if reasons else []
    risks = ["Vijesti su javne i cijena ih često već sadrži."]
    vals = [v for v in comps.values() if v is not None]
    if len({np.sign(v) for v in vals if abs(v) >= 0.25}) > 1:
        risks.append("Komponente se ne slažu (npr. makro protiv vijesti).")
    if ns is None:
        risks.append("Premalo relevantnih vijesti za pouzdanu ocjenu sentimenta.")
    if mi_demo:
        risks.append("Mikro fundamenti su DEMO podaci.")
    if inst.asset_class == "crypto":
        risks.append("Kripto: visoka volatilnost, nema klasičnih fundamenata.")
    v = instrument_view(db, inst, set(), None)
    if v["is_demo"]:  # US index CFD without the MT5 bridge: the official daily close from FRED, not DEMO prices
        from app.services.quant import index_close

        ic = index_close(inst.symbol)
        if ic:
            v = {**v, "price": ic["price"], "change_1d": ic["price"] / ic["prev"] - 1, "is_demo": False}
    alloc = SZ.investment_allocation(user.account_size, inst.asset_class)
    return {
        "symbol": inst.symbol,
        "name": inst.name,
        "asset_class": inst.asset_class,
        "price": v["price"],
        "change_1d": v["change_1d"],
        "is_demo": v["is_demo"] or mi_demo,
        "components": comps,
        "weights": w,
        "total": total,
        "rec": rec,
        "confidence": conf,
        "reasons": reasons,
        "risks": risks,
        "n_news": len(news),
        "n_scored": sum(1 for x in scored if x["s"] != 0),
        "news": [
            {
                "time": x["item"].published_at.isoformat(),
                "title": x["item"].title,
                "source": x["item"].source,
                "url": x["item"].url,
                "impact": x["item"].impact,
                "sentiment": x["s"],
                "kind": x["item"].kind,
                "meaning": explain(x["item"].title, x["item"].summary or "", inst.asset_class, inst.symbol),
            }
            for x in scored[:12]
        ],
        "macro_status": "ok"
        if ms is not None
        else ("greška: " + macro["error"] if macro.get("error") else "nema podataka"),
        "allocation": alloc,
        "validated": False,
    }


# ------------------------------------------------------------------ paper record, outcomes, push
def _close_on_or_after(candles, t: datetime) -> float | None:
    for c in candles:
        ts = c.ts if c.ts.tzinfo else c.ts.replace(tzinfo=UTC)
        if ts >= t:
            return c.close
    return None


def evaluate_outcomes(db: Session) -> int:
    """Fill 1/5/20-day returns (and the SPY benchmark) for recommendations old enough. Uses daily closes only after
    the recommendation time (no look-ahead)."""
    now = datetime.now(UTC)
    rows = db.scalars(select(NewsRecommendation).where(NewsRecommendation.created_at >= now - timedelta(days=60))).all()
    bench = get_series(db, BENCH, "1d", 120)
    done = 0
    cache: dict[str, list] = {}
    for r in rows:
        oc = dict(r.outcomes or {})
        for h in HORIZONS:
            if str(h) in oc or r.price is None:
                continue
            t = (r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=UTC)) + timedelta(days=h)
            if t > now - timedelta(hours=6):
                continue
            if r.symbol not in cache:
                cache[r.symbol] = get_series(db, r.symbol, "1d", 120).candles
            p = _close_on_or_after(cache[r.symbol], t)
            b = _close_on_or_after(bench.candles, t) if r.bench_price and not bench.is_demo else None
            if p is None:
                continue
            oc[str(h)] = {"ret": p / r.price - 1, "bench": (b / r.bench_price - 1) if b and r.bench_price else None}
            done += 1
        r.outcomes = oc
    db.commit()
    return done


def run(db: Session) -> dict:
    """Worker job: assess all instruments, record recommendation changes (at most one snapshot per day), push."""
    from app.services.notifier import notify

    users = list(db.scalars(select(User)))
    if not users:
        return {"assessed": 0}
    user = users[0]
    macro = macro_inputs()
    from app.core.config import get_settings
    from app.services import sec_facts

    if get_settings().sec_user_agent:
        for inst in db.scalars(select(Instrument).where(Instrument.asset_class == "stock")):
            sec_facts.facts_for(inst.symbol)
    from app.services import cot as COT
    from app.services import crypto_fund

    COT.latest(fetch_if_stale=True)
    cf = state.get("crypto_fund")
    if not cf or datetime.fromisoformat(cf["at"]) < datetime.now(UTC) - timedelta(hours=24):
        crypto_fund.refresh()
    bench_v = get_series(db, BENCH, "1d", 5)
    # never compare against a DEMO benchmark: without a real SPY price the excess return is not measured
    bench_p = bench_v.candles[-1].close if bench_v.candles and not bench_v.is_demo else None
    day0 = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    recorded = pushed = 0
    for inst in db.scalars(select(Instrument).where(Instrument.in_watchlist.is_(True))):
        a = assess(db, user, inst, macro)
        prev = db.scalars(
            select(NewsRecommendation)
            .where(NewsRecommendation.symbol == inst.symbol)
            .order_by(NewsRecommendation.created_at.desc())
            .limit(1)
        ).first()
        changed = prev is None or prev.rec != a["rec"]
        if changed or (prev is not None and prev.created_at < day0):
            db.add(
                NewsRecommendation(
                    symbol=inst.symbol,
                    rec=a["rec"],
                    score=a["total"],
                    confidence=a["confidence"],
                    components=a["components"],
                    price=a["price"],
                    bench_price=bench_p,
                    is_demo=a["is_demo"],
                    outcomes={},
                )
            )
            db.commit()
            recorded += 1
        if should_push(prev, a["rec"], a["total"]):
            sent_today = (
                db.scalar(
                    select(func.count())
                    .select_from(NotificationLog)
                    .where(
                        NotificationLog.category == "news_desk",
                        NotificationLog.created_at >= day0,
                        NotificationLog.status == "sent",
                    )
                )
                or 0
            )
            if sent_today < PUSH_PER_DAY:
                label = {"KUPI": "KUPI / ULOŽI", "PRODAJ": "PRODAJ / IZBJEGAVAJ", "DRZI": "DRŽI"}.get(
                    a["rec"], a["rec"]
                )
                status = notify(
                    db,
                    user,
                    "news_desk",
                    f"{inst.symbol}: {label} (vijesti i fundamenti)",
                    f"Ocjena {a['total']:+.1f}, sigurnost {a['confidence']}."
                    + (" DEMO podaci." if a["is_demo"] else ""),
                    url=f"/trzista/{inst.symbol}",
                    dedup_key=f"news_desk:{inst.symbol}:{a['rec']}:{day0.date()}",
                )
                pushed += status == "sent"
    filled = evaluate_outcomes(db)
    return {
        "recorded": recorded,
        "pushed": pushed,
        "outcomes_filled": filled,
        "macro": "ok" if macro.get("series") else macro.get("error"),
    }


def evaluate(db: Session, recs: tuple[str, ...] = ("KUPI", "PRODAJ")) -> dict:
    """Paper record: hit rate and mean excess return vs SPY per horizon; chronological train/val/test thirds."""
    rows = db.scalars(
        select(NewsRecommendation)
        .where(NewsRecommendation.rec.in_(recs), NewsRecommendation.is_demo.is_(False))
        .order_by(NewsRecommendation.created_at)
    ).all()
    first = db.scalar(select(func.min(NewsItem.published_at)))
    all_recs = db.scalars(select(NewsRecommendation).where(NewsRecommendation.rec.in_(recs))).all()
    now = datetime.now(UTC)
    oldest = min((r.created_at for r in rows), default=None)
    if oldest is not None and oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=UTC)
    out: dict = {
        "n_recs": len(rows),
        "n_demo": len(all_recs) - len(rows),
        "first_rec": oldest.isoformat() if oldest else None,
        "days_tracked": (now - oldest).days if oldest else 0,
        "news_archive_from": first.isoformat() if first else None,
        "horizons": {},
    }
    for h in HORIZONS:
        xs = []
        raw = []
        for r in rows:
            o = (r.outcomes or {}).get(str(h))
            if not o:
                continue
            d = -1 if r.rec == "PRODAJ" else 1
            raw.append(d * o["ret"])  # was the direction right (without the index)?
            if o.get("bench") is not None:
                xs.append(d * (o["ret"] - o["bench"]))
        n = len(xs)
        res: dict = {"n": n, "n_direction": len(raw)}
        if raw:
            res["hit_direction"] = float((np.array(raw) > 0).mean())
            res["mean_direction"] = float(np.mean(raw))
        if n:
            arr = np.array(xs)
            res.update({"hit_rate": float((arr > 0).mean()), "mean_excess": float(arr.mean())})
            if n >= 30:
                se = arr.std(ddof=1) / math.sqrt(n)
                res["t"] = float(arr.mean() / se) if se > 0 else None
                k = n // 3
                res["split"] = {
                    "train": float(arr[:k].mean()),
                    "val": float(arr[k : 2 * k].mean()),
                    "test": float(arr[2 * k :].mean()),
                }
        out["horizons"][str(h)] = res
    h20 = out["horizons"].get("20", {})
    if h20.get("n", 0) < 30:
        verdict = (
            "Još nema dokaza: premalo preporuka s izmjerenim ishodom (treba ≥ 30 na 20 dana). "
            "Preporuke su samo informativne."
        )
        edge = None
    elif (h20.get("t") or 0) > 2 and h20.get("split", {}).get("test", 0) > 0:
        verdict = "Preporuke su do sada bile bolje od indeksa (t > 2, pozitivno i na test trećini). Live test traje."
        edge = True
    else:
        verdict = (
            "Nema prednosti pred indeksom (SPY): preporuke iz vijesti i fundamenata do sada nisu bolje "
            "od pasivnog ulaganja."
        )
        edge = False
    out["verdict"] = verdict
    out["edge"] = edge
    out["historical_backtest"] = (
        "Arhiva povijesnih vijesti s točnim vremenom objave ne postoji u bazi; backtest na povijesnim vijestima "
        "pokreće se nad prikupljenom arhivom (kronološki train/val/test) kad ima dovoljno podataka."
    )
    return out


def evaluate_lean(db: Session) -> dict:
    """Direction of the score itself (above or below 0), also when it was too weak for KUPI / PRODAJ. Measured on
    real prices only. Gives a first, weaker reading long before there are 30 KUPI / PRODAJ calls."""
    rows = db.scalars(
        select(NewsRecommendation).where(NewsRecommendation.is_demo.is_(False), NewsRecommendation.score.is_not(None))
    ).all()
    out: dict = {"n": sum(1 for r in rows if r.score), "horizons": {}}
    for h in HORIZONS:
        xs = [
            (1 if (r.score or 0) > 0 else -1) * (r.outcomes or {})[str(h)]["ret"]
            for r in rows
            if r.score and str(h) in (r.outcomes or {})
        ]
        res: dict = {"n": len(xs)}
        if xs:
            arr = np.array(xs)
            res.update({"hit": float((arr > 0).mean()), "mean": float(arr.mean())})
        out["horizons"][str(h)] = res
    return out


def collection(db: Session) -> dict:
    """What has been recorded so far and when the first outcomes can be measured, so an empty screen is explained."""
    rows = db.scalars(select(NewsRecommendation)).all()
    real = [r for r in rows if not r.is_demo]
    by: dict[str, int] = {}
    for r in real:
        by[r.rec] = by.get(r.rec, 0) + 1
    first = min((r.created_at for r in real), default=None)
    if first is not None and first.tzinfo is None:
        first = first.replace(tzinfo=UTC)
    pending = sum(1 for r in real if r.price is not None and len(r.outcomes or {}) < len(HORIZONS))
    measured = sum(1 for r in real if (r.outcomes or {}).get("1"))
    return {
        "total": len(rows),
        "real": len(real),
        "demo": len(rows) - len(real),
        "by_rec": by,
        "symbols": sorted({r.symbol for r in real}),
        "first": first.isoformat() if first else None,
        "first_1d": (first + timedelta(days=1, hours=6)).isoformat() if first else None,
        "first_20d": (first + timedelta(days=20, hours=6)).isoformat() if first else None,
        "measured_1d": measured,
        "pending": pending,
    }


def history(db: Session, symbol: str, limit: int = 30) -> list[dict]:
    rows = db.scalars(
        select(NewsRecommendation)
        .where(NewsRecommendation.symbol == symbol)
        .order_by(NewsRecommendation.created_at.desc())
        .limit(limit)
    ).all()
    return [
        {
            "time": r.created_at.isoformat(),
            "rec": r.rec,
            "score": r.score,
            "confidence": r.confidence,
            "price": r.price,
            "is_demo": r.is_demo,
            "outcomes": r.outcomes,
        }
        for r in rows
    ]
