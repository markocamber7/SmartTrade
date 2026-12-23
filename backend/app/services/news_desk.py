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
    "USD": [
        "fed",
        "fomc",
        "powell",
        "u.s.",
        "us ",
        "united states",
        "american",
        "dollar",
        "treasury",
        "nonfarm",
        "sad ",
    ],
    "EUR": ["ecb", "lagarde", "euro", "eurozone", "euro area", "german", "germany", "france", "french", "ifo", "zew"],
    "GBP": ["bank of england", "boe", "sterling", "pound", "uk ", "britain", "british", "bailey"],
    "JPY": ["boj", "bank of japan", "yen", "japan", "japanese", "tankan", "ueda"],
    "AUD": ["rba", "reserve bank of australia", "australia", "aussie"],
    "NZD": ["rbnz", "new zealand", "kiwi"],
    "CAD": ["bank of canada", "boc ", "canada", "canadian", "loonie"],
    "CHF": ["snb", "swiss", "franc ", "switzerland"],
}
ASSET_WORDS = {"XAU": ["gold", "zlato", "bullion"], "XAG": ["silver", "srebro"]}
# economic data: (Croatian label, keywords, True when a higher number is bad for the currency)
TOPICS = [
    ("inflacija", ["cpi", "inflation", "pce", "consumer prices", "ppi", "producer prices", "inflacij"], False),
    ("zaposlenost", ["payrolls", "non-farm", "nfp", "jobs report", "employment change", "job growth", "hiring"], False),
    ("nezaposlenost", ["unemployment", "jobless", "nezaposlen"], True),
    ("BDP / rast gospodarstva", ["gdp", "bdp", "economic growth"], False),
    ("PMI / aktivnost tvrtki", ["pmi", "ism "], False),
    ("maloprodaja / potrošnja", ["retail sales", "consumer spending", "maloprodaj"], False),
    ("plaće", ["wages", "wage growth", "average earnings"], False),
]
STRONG = [
    "higher than expected",
    "above expectations",
    "above forecast",
    "beats",
    "rises",
    "rose",
    "jumps",
    "jumped",
    "accelerates",
    "accelerated",
    "hotter",
    "rise",
    "stronger",
    "strong",
    "surges",
    "surged",
    "climbs",
    "climbed",
    "rebounds",
    "expands",
    "expanded",
    "gains",
    "higher",
    "raste",
    "porasla",
    "porastao",
    "iznad očekivanja",
]
WEAK = [
    "lower than expected",
    "below expectations",
    "below forecast",
    "misses",
    "missed",
    "falls",
    "fell",
    "slows",
    "slowed",
    "cools",
    "cooled",
    "fall",
    "weaker",
    "weak",
    "drops",
    "dropped",
    "declines",
    "declined",
    "contracts",
    "contraction",
    "shrinks",
    "slumps",
    "lower",
    "eases",
    "eased",
    "pada",
    "pala",
    "pao",
    "ispod očekivanja",
]
MOVE_UP = ["rises", "gains", "strengthens", "jumps", "rallies", "climbs", "surges", "firms", "jača", "raste"]
MOVE_DN = ["falls", "weakens", "slides", "drops", "tumbles", "slumps", "sinks", "slabi", "pada"]
GEO_OFF = [
    "war",
    "attack",
    "attacks",
    "missile",
    "missiles",
    "airstrike",
    "airstrikes",
    "sanctions",
    "tensions",
    "conflict",
    "escalation",
    "escalates",
    "invasion",
    "hormuz",
    "red sea",
    "houthi",
    "houthis",
    "rat",
    "napad",
    "sukob",
    "napetosti",
    "eskalacija",
]
GEO_ON = ["ceasefire", "truce", "peace deal", "peace talks", "de-escalation", "trade deal", "primirje"]
OIL_WORDS = ["oil", "crude", "brent", "wti", "opec", "nafta"]
INTERVENTION = ["intervention", "intervene", "intervened", "intervenes", "intervencij"]
# how a currency usually reacts: SAFE to risk-off (fear), OIL to a rising oil price
SAFE = {"JPY": 1.0, "CHF": 1.0, "XAU": 1.0, "USD": 0.5, "XAG": 0.4, "EUR": 0.0, "GBP": -0.2, "CAD": -0.5}
SAFE |= {"NOK": -0.5, "AUD": -1.0, "NZD": -1.0}
OILS = {"CAD": 1.0, "NOK": 1.0, "JPY": -0.5, "EUR": -0.2}


# ------------------------------------------------------------------ pure, tested functions
def reliability(source: str) -> float:
    s = source.lower()
    for k, v in RELIABILITY.items():
        if k in s:
            return v
    return 0.6


def _has(text: str, words: list[str]) -> int:
    return sum(1 for w in words if re.search(rf"(?<![a-zčćšđž]){re.escape(w)}", text))


def _hasx(text: str, words: list[str]) -> int:
    """Whole-word count (so "war" does not match "warns" and "oil" not "toil")."""
    return sum(1 for w in words if re.search(rf"(?<![a-zčćšđž]){re.escape(w)}(?![a-zčćšđž])", text))


CCY_NAME = {
    "USD": "dolar",
    "EUR": "euro",
    "GBP": "funta",
    "JPY": "jen",
    "AUD": "australski dolar",
    "NZD": "novozelandski dolar",
    "CAD": "kanadski dolar",
    "CHF": "švicarski franak",
    "XAU": "zlato",
    "XAG": "srebro",
}


def _adj(ccy: str, strong: bool) -> str:
    """Croatian adjective that agrees with the currency's gender: jači dolar, jača funta, jače zlato."""
    end = "a" if ccy == "GBP" else "e" if ccy in ("XAU", "XAG") else "i"
    return ("jač" if strong else "slabij") + end


def _move_of(text: str, names: list[str]) -> int:
    """+1 / -1 when a move word follows one of `names` within 3 words ("dollar weakens"), else 0."""
    for nm in names:
        for w, sgn in [(x, 1) for x in MOVE_UP] + [(x, -1) for x in MOVE_DN]:
            pat = rf"(?<![a-zčćšđž]){re.escape(nm.strip())}\w*(?:\W+\w+){{0,3}}?\W+{re.escape(w)}(?![a-zčćšđž])"
            if re.search(pat, text):
                return sgn
    return 0


def _arrow(up: bool) -> str:
    return "GORE" if up else "DOLJE"


def read_news(title: str, summary: str, asset_class: str, symbol: str) -> tuple[float, str]:
    """(tone -1..+1 for the instrument, one plain sentence why). Fixed keyword rules, in this order: calendar
    announcement, central-bank tone, intervention, economic data, geopolitics, oil, the currency's own move.
    For a pair, news that makes the base currency stronger is positive and the quote currency negative."""
    t = f" {title} {summary} ".lower()
    sym = symbol.upper()
    pair = asset_class in ("fx", "metal") and len(sym) == 6
    base, quote = (sym[:3], sym[3:]) if pair else ("", "")
    what = "zlato" if sym.startswith("XAU") else "srebro" if sym.startswith("XAG") else sym
    sides = ((base, 1), (quote, -1)) if pair else ()

    def mentioned(ccy: str) -> bool:
        return bool(_has(t, CCY_WORDS.get(ccy, []) + ASSET_WORDS.get(ccy, [])))

    # 0) calendar announcement "USD: CPI m/m" (future event: no tone, but what each outcome would mean)
    m = re.match(r"\s*([A-Z]{3}):\s*(.+)$", title)
    if m and m.group(1) in CCY_NAME:
        ccy, ev = m.group(1), m.group(2).strip()
        fc = re.search(r"forecast:\s*([^,]+)", summary or "")
        fc_s = f" (prognoza {fc.group(1).strip()})" if fc else ""
        inverse = bool(_has(ev.lower(), ["unemployment", "jobless", "claims"]))
        good = "niža od prognoze" if inverse else "jača / viša od prognoze"
        bad = "viša od prognoze" if inverse else "slabija / niža od prognoze"
        if pair and ccy in (base, quote):
            up = ccy == base
            return 0.0, (
                f"Najava: {ev} za {ccy}{fc_s}. Ako objava bude {good} → obično {_adj(ccy, True)} "
                f"{CCY_NAME[ccy]} → {what} češće ide {'gore' if up else 'dolje'}; ako bude {bad} → češće "
                f"{'dolje' if up else 'gore'}. Bez ulaza ±15 min oko objave."
            )
        if not pair and ccy == "USD":
            return 0.0, (
                f"Najava: {ev} za SAD{fc_s}. Jači podaci ili viša inflacija znače dulje visoke kamate → {sym} "
                "češće dolje; slabiji podaci → češće gore. Bez ulaza ±15 min oko objave."
            )
        return 0.0, f"Najava: {ev} za {ccy}. To nije valuta iz {sym}, pa je izravni utjecaj obično mali."

    hawk, dove = _has(t, HAWK), _has(t, DOVE)
    # 1) central-bank tone about one of the pair's currencies
    if pair and hawk != dove:
        tight = hawk > dove
        policy = "strože (više kamate ili dulje visoke)" if tight else "blaže (niže kamate)"
        for ccy, sign in sides:
            if mentioned(ccy) and ccy in CCY_WORDS:
                up = (1 if tight else -1) * sign > 0
                return float(1 if up else -1), (
                    f"Vijest zvuči {policy} za {ccy} → obično {_adj(ccy, tight)} {CCY_NAME.get(ccy, ccy)} → "
                    f"{what} češće ide {_arrow(up)}."
                )
    if not pair:  # company / coin specific words first
        p, n = _has(t, POS), _has(t, NEG)
        if p != n:
            up = p > n
            why = (
                "dobre vijesti (rast, odobrenje, priljev, bolji rezultat)"
                if up
                else "loše vijesti (pad, gubitak, istraga, odljev)"
            )
            return float(np.clip((p - n) / max(p + n, 1), -1, 1)), (
                f"Zvuči kao {why} → to obično gura {sym} {_arrow(up)}."
            )
        if hawk != dove and (mentioned("USD") or asset_class in ("index", "crypto")):
            up = dove > hawk
            return (0.5 if up else -0.5), (
                f"Vijest zvuči {'blaže (niže kamate)' if up else 'strože (više kamate)'} za Fed → "
                f"{'jeftiniji' if up else 'skuplji'} novac → {sym} češće ide {_arrow(up)}."
            )
    strong, weak = _hasx(t, STRONG), _hasx(t, WEAK)
    # 2) intervention to support a currency (mostly the yen)
    if pair and _has(t, INTERVENTION):
        for ccy, sign in sides:
            if mentioned(ccy):
                up = sign > 0
                return (0.8 if up else -0.8), (
                    f"Moguća intervencija za {CCY_NAME.get(ccy, ccy)} → {CCY_NAME.get(ccy, ccy)} obično naglo "
                    f"{'jača' if ccy != 'XAU' else 'raste'} → {what} češće ide {_arrow(up)}."
                )
    # 3) economic data
    topic = next(((lab, inv) for lab, words, inv in TOPICS if _has(t, words)), None)
    if topic and strong != weak:
        lab, inverse = topic
        higher = strong > weak
        good = higher != inverse  # good for the currency / economy
        if pair:
            for ccy, sign in sides:
                if mentioned(ccy) and ccy in CCY_WORDS:
                    up = (sign > 0) == good
                    name = CCY_NAME.get(ccy, ccy)
                    if lab == "inflacija":
                        why = (
                            f"Inflacija za {ccy} {'viša' if higher else 'niža'} → središnja banka može "
                            f"{'dulje držati visoke kamate' if higher else 'prije spustiti kamate'}"
                        )
                    else:
                        why = f"Podaci ({lab}) za {ccy} su {'bolji' if good else 'slabiji'}"
                    return (
                        0.6 if up else -0.6
                    ), f"{why} → obično {_adj(ccy, good)} {name} → {what} češće ide {_arrow(up)}."
        elif not any(mentioned(c) for c in CCY_WORDS if c != "USD"):
            if lab == "inflacija":
                up = not higher
                return (0.5 if up else -0.5), (
                    f"Inflacija u SAD {'viša' if higher else 'niža'} → kamate "
                    f"{'dulje visoke' if higher else 'mogu pasti'} → {sym} češće ide {_arrow(up)}."
                )
            return (0.4 if good else -0.4), (
                f"Podaci ({lab}) su {'bolji' if good else 'slabiji'} → {'dobro' if good else 'loše'} za tvrtke i "
                f"potražnju → {sym} češće ide {_arrow(good)} (ali jaki podaci mogu i dići kamate)."
            )
    # 4) geopolitics: fear sends money to safe havens, calm back to risk
    off, on = _hasx(t, GEO_OFF), _hasx(t, GEO_ON)
    if off != on:
        fear = off > on
        head = (
            "Geopolitičke napetosti → novac bježi u sigurno (jen, franak, dolar, zlato)"
            if fear
            else "Smirivanje napetosti → novac se vraća u rizičnu imovinu"
        )
        if pair:
            d = SAFE.get(base, 0.0) - SAFE.get(quote, 0.0)
            if d:
                up = (d > 0) == fear
                return (0.5 if up else -0.5), f"{head} → {what} češće ide {_arrow(up)}."
        elif asset_class in ("index", "stock", "etf", "crypto"):
            up = not fear
            return (
                0.5 if up else -0.5
            ), f"{head} → dionice i kripto češće {'rastu' if up else 'padaju'} → {sym} {_arrow(up)}."
    # 5) oil price
    if pair and _hasx(t, OIL_WORDS) and strong != weak:
        d = OILS.get(base, 0.0) - OILS.get(quote, 0.0)
        if d:
            oil_up = strong > weak
            up = (d > 0) == oil_up
            return (0.4 if up else -0.4), (
                f"Nafta {'raste' if oil_up else 'pada'} → valute izvoznika nafte (CAD, NOK) obično "
                f"{'jačaju' if oil_up else 'slabe'}, a jen {'slabi' if oil_up else 'jača'} → {what} češće ide "
                f"{_arrow(up)}."
            )
    # 6) the currency's (or metal's) own move: "dollar weakens", "yen slides" (move word within 3 words after the name)
    if pair:
        for ccy, sign in sides:
            mv = _move_of(t, CCY_WORDS.get(ccy, []) + ASSET_WORDS.get(ccy, []))
            if mv:
                up = (sign > 0) == (mv > 0)
                return (0.4 if up else -0.4), (
                    f"Vijest kaže da {CCY_NAME.get(ccy, ccy)} {'jača' if mv > 0 else 'slabi'} → {what} "
                    f"češće ide {_arrow(up)} (često već ugrađeno u cijenu)."
                )
        named = [CCY_NAME.get(c, c) for c, _ in sides if mentioned(c)]
        if named:
            return 0.0, (
                f"Vijest spominje {' i '.join(named)}, ali bez jasnog smjera (nije jasno je li dobra ili loša), "
                f"pa sama po sebi ne pomiče {sym}."
            )
        if hawk != dove:
            return 0.0, f"Vijest spominje kamate, ali ne valutu iz para {sym}, pa je utjecaj nejasan."
        return 0.0, (
            f"Vijest nije izravno o {base}/{quote} ni o kamatama, pa je izravni utjecaj na {sym} vjerojatno mali."
        )
    return 0.0, f"Vijest je neutralnog tona za {sym} — sama po sebi ne govori kamo će cijena."


def sentiment(title: str, summary: str, asset_class: str, symbol: str) -> float:
    """-1..+1 for the instrument (see `read_news`)."""
    return read_news(title, summary, asset_class, symbol)[0]


def explain(title: str, summary: str, asset_class: str, symbol: str) -> str:
    """One plain-language sentence: what this headline usually means for the instrument and why.
    Same rules as `sentiment`, so the text never claims more than the score does."""
    return read_news(title, summary, asset_class, symbol)[1]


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
    # the 2-year yield drives the score; when FRED did not give it, the 10-year (nominal, then real) stands in
    rate = next((sid for sid in ("DGS2", "DGS10", "DFII10") if sid in s), None)
    if rate is None:
        return None, []
    d2 = s[rate]["chg20"]
    usd = float(np.clip(d2 / 0.25, -2, 2))  # +25 bp in a month ≈ +1 for USD
    name = {"DGS2": "2-g. prinos SAD", "DGS10": "10-g. prinos SAD", "DFII10": "realni prinos 10 g."}[rate]
    why = [f"FRED {rate} ({name}) {s[rate]['last']:.2f} %, promjena 20 dana {d2 * 100:+.0f} bp"]
    if rate != "DGS2":
        why.append("2-g. prinos (DGS2) trenutno nije pročitan, pa se koristi " + rate)
    real = None
    if "DFII10" in s and rate != "DFII10":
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
    inst = db.get(Instrument, symbol)
    if inst is not None and inst.asset_class != "stock":
        return None, [], False  # the ETF/metal scan score is built from this desk's own macro/COT/news: no double count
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


def class_fundamentals(db: Session, inst: Instrument, macro: dict | None = None) -> tuple[float | None, list[str]]:
    """Fundamentals for ETFs, crypto, metals and indices (no balance sheet): FRED macro, CFTC COT, news tone and,
    for crypto, CoinGecko size/liquidity/dilution. Returns -2..2 (None without any source) and the reasons."""
    from app.services import cot as COT
    from app.services import crypto_fund

    macro = macro if macro is not None else macro_inputs(fetch=False)
    ms, mwhy = macro_score(inst.asset_class, inst.symbol, macro)
    mi, miwhy = crypto_fund.for_symbol(inst.symbol) if inst.symbol.upper().endswith("USDT") else (None, [])
    cs, cwhy = COT.for_symbol(inst.symbol)
    now = datetime.now(UTC)
    items = []
    for n in linked_news(db, inst):
        pub = n.published_at if n.published_at.tzinfo else n.published_at.replace(tzinfo=UTC)
        s = sentiment(n.title, n.summary or "", inst.asset_class, inst.symbol)
        items.append((s, (now - pub).total_seconds() / 3600, reliability(n.source)))
    ns = news_score(items)
    total = combine({"macro": ms, "micro": mi, "news": ns, "cot": cs}, DEFAULT_WEIGHTS)
    why = []
    for lab, v, w in (("makro", ms, mwhy), ("kripto mreža", mi, miwhy), ("COT", cs, cwhy), ("vijesti", ns, [])):
        if v is not None:
            why.append(f"{lab} {v:+.1f}".replace(".", ",") + (f" ({w[0]})" if w else ""))
    return total, why or ["nema podataka (FRED, COT, vijesti)"]


def weights_for(user: User) -> dict[str, float]:
    w = {**DEFAULT_WEIGHTS, **(user.news_weights or {})}
    return {k: float(max(0.0, min(1.0, w[k]))) for k in DEFAULT_WEIGHTS}


def assess(db: Session, user: User, inst: Instrument, macro: dict | None = None, fetch: bool = True) -> dict:
    """fetch=False: stored prices only (used when many instruments are assessed in one web request)."""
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
    v = instrument_view(db, inst, set(), None, fetch=fetch)
    if v["is_demo"]:  # US index CFD without the MT5 bridge: the official daily close from FRED, not DEMO prices
        from app.services.quant import index_close

        ic = index_close(inst.symbol, wait=fetch)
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
    cf = state.get("crypto_fund") or {}
    now = datetime.now(UTC)
    need = not cf.get("coins") or datetime.fromisoformat(cf["at"]) < now - timedelta(hours=24)
    waited = not cf.get("failed_at") or datetime.fromisoformat(cf["failed_at"]) < now - timedelta(hours=1)
    if need and waited:  # after a failure: again in an hour, not only the next day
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
