"""Baza znanja (lab that learns from videos): sources -> documents -> concepts -> strategy ideas -> backtest -> report.

What it does and what it deliberately does not do:
- It never scrapes YouTube or X pages (their terms forbid automated scraping/downloading). Text comes from
  (a) transcripts/notes the user pastes or uploads, (b) the official YouTube Data API v3 (public title + description of
  new videos) when YOUTUBE_API_KEY is set, (c) built-in summaries of publicly described ICT concepts, labelled as ours.
- Concepts are found with a fixed keyword dictionary (deterministic); if ANTHROPIC_API_KEY is set, Claude may add
  concepts, but only keys from the same dictionary are accepted.
- Ideas are mapped to existing, causal detectors (engine/strategies). A concept without a detector is shown as
  "nema građevnog bloka" and is NOT tested (nothing is invented).
- Every idea is backtested with the lab protocol: EURUSD+GBPUSD, train 2022–23 / val 2024, costs, each symbol and period
  n ≥ 30 and mean R > 0, BH-FDR p < 0.05 over every variant the knowledge lab ever tested. The 2025 test year is never
  opened here. Passing = "prošlo filtar (NEPOTVRĐENO)", never "profitabilno".
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import state
from app.core.config import get_settings
from app.models import KnowledgeDoc, KnowledgeSource, StrategyIdea, User

MIN_N = 30
FDR_Q = 0.05

# ---------------------------------------------------------------- dictionary of concepts
# key, name, Croatian definition, keywords (regex, case-insensitive), building block in our code (None = not coded)
CONCEPTS: list[dict[str, Any]] = [
    {
        "key": "liquidity",
        "name": "Likvidnost (BSL/SSL)",
        "words": [
            r"liquidit",
            r"likvidnost",
            r"\bBSL\b",
            r"\bSSL\b",
            r"buy ?side",
            r"sell ?side",
            r"stop(s|ovi)? (iznad|ispod)",
        ],
        "hr": "Nalozi (stopovi) iznad starih vrhova (buy-side) i ispod starih dna (sell-side) koje cijena ide uzeti.",
        "block": "families.LiquidityTracker (nepokupljeni swingovi)",
    },
    {
        "key": "sweep",
        "name": "Sweep / stop hunt",
        "words": [
            r"sweep",
            r"stop ?hunt",
            r"\braid",
            r"liquidity grab",
            r"run on (stops|liquidity)",
            r"pokupi(o|la)? likvidnost",
            r"uzme? (high|low)",
        ],
        "hr": "Fitilj prođe kroz razinu likvidnosti i cijena se vrati — 'pokupljeni' stopovi.",
        "block": "mentors.detect_ict2022 / families._sweep_then_cisd",
    },
    {
        "key": "fvg",
        "name": "Fair Value Gap (FVG)",
        "words": [r"fair value gap", r"\bFVG", r"imbalance", r"neravnote"],
        "hr": "Rupa između fitilja 1. i 3. svijeće u snažnom pomaku; cijena se često vrati 'popuniti' je.",
        "block": "features.fvgs()",
    },
    {
        "key": "ifvg",
        "name": "Inverzni FVG",
        "words": [r"inversion fvg", r"\bIFVG", r"inverzn"],
        "hr": "FVG kroz koji je cijena zatvorila pa ga koristi kao razinu s druge strane.",
        "block": None,
    },
    {
        "key": "order_block",
        "name": "Order block",
        "words": [r"order ?block", r"\bOB\b"],
        "hr": "Zadnja suprotna svijeća prije snažnog pomaka; zona gdje se očekuje reakcija.",
        "block": None,
    },
    {
        "key": "breaker",
        "name": "Breaker block",
        "words": [r"breaker"],
        "hr": "Order block koji je probijen i postaje podrška/otpor s druge strane.",
        "block": None,
    },
    {
        "key": "unicorn",
        "name": "Unicorn model",
        "words": [r"unicorn"],
        "hr": "Breaker block koji se preklapa s FVG-om.",
        "block": None,
    },
    {
        "key": "mss",
        "name": "Market Structure Shift (MSS) / CHoCH",
        "words": [
            r"market structure shift",
            r"\bMSS\b",
            r"change of character",
            r"\bCHoCH",
            r"shift in (market )?structure",
            r"promjen[ae] strukture",
        ],
        "hr": "Zatvaranje iza zadnjeg suprotnog swinga nakon sweepa — prvi znak okreta.",
        "block": "mentors.detect_ict2022 (MSS = zatvaranje iza potvrđenog swinga)",
    },
    {
        "key": "bos",
        "name": "Break of Structure (BOS)",
        "words": [r"break of structure", r"\bBOS\b"],
        "hr": "Probijanje swinga u smjeru trenda (nastavak).",
        "block": "features.SwingBook",
    },
    {
        "key": "displacement",
        "name": "Displacement (pomak)",
        "words": [r"displacement", r"energetic", r"snaž\w* pomak"],
        "hr": "Nagli, velik pomak svijećama s malim fitiljima koji ostavlja FVG.",
        "block": "mentors.detect_ict2022 (FVG u pomaku)",
    },
    {
        "key": "cisd",
        "name": "CISD",
        "words": [r"\bCISD", r"change in (the )?state of delivery"],
        "hr": "Zatvaranje iza otvaranja zadnjeg niza suprotnih svijeća — promjena isporuke cijene.",
        "block": "families._cisd_level / families.wick_cisd",
    },
    {
        "key": "ote",
        "name": "Optimal Trade Entry (OTE)",
        "words": [r"\bOTE\b", r"optimal trade entry", r"62\s?%?", r"70[.,]5", r"\b79\s?%"],
        "hr": "Ulaz u zoni 62–79 % povlačenja zadnjeg pomaka (sredina 70,5 %).",
        "block": "mentors.detect_ict2022 entry=ote",
    },
    {
        "key": "premium_discount",
        "name": "Premium / discount",
        "words": [r"premium", r"discount", r"equilibrium"],
        "hr": "Iznad 50 % raspona je 'skupo' (prodaja), ispod 'jeftino' (kupnja).",
        "block": None,
    },
    {
        "key": "killzone",
        "name": "Killzone",
        "words": [r"kill ?zone", r"london open", r"new york open", r"ny open", r"london session", r"new york session"],
        "hr": "Vremenski prozori najveće aktivnosti (London 02–05, New York 07–10 NY vrijeme).",
        "block": "families.SESSIONS",
    },
    {
        "key": "silver_bullet",
        "name": "Silver Bullet",
        "words": [r"silver bullet"],
        "hr": "FVG u prozoru 10–11 h NY (ili 03–04, 14–15) nakon sweepa likvidnosti.",
        "block": "families.detect_silver_bullet",
    },
    {
        "key": "judas",
        "name": "Judas swing",
        "words": [r"judas"],
        "hr": "Lažni pomak na otvaranju (London) u suprotnom smjeru od pravog pomaka dana.",
        "block": "mentors.detect_judas",
    },
    {
        "key": "po3",
        "name": "Power of 3 / AMD",
        "words": [r"power of (3|three)", r"\bAMD\b", r"\bPO3\b", r"accumulation,? manipulation", r"akumulacij"],
        "hr": "Akumulacija (Azija), manipulacija (lažni pomak), distribucija (pravi pomak dana).",
        "block": "mentors.detect_judas target=pdhl",
    },
    {
        "key": "midnight_open",
        "name": "Ponoćni open (NY 00:00)",
        "words": [r"midnight open", r"true day open", r"ponoćn"],
        "hr": "Cijena u 00:00 po NY; referenca za premium/discount dana.",
        "block": "mentors._midnight_open",
    },
    {
        "key": "quarterly",
        "name": "Quarterly theory / true open",
        "words": [r"quarterly theory", r"true open", r"90.?min(ute)? cycle", r"\bQ[1-4]\b"],
        "hr": "Dan/sesija podijeljeni na četvrtine (AMDX); true open = početak 2. četvrtine.",
        "block": "families.detect_quarterly",
    },
    {
        "key": "smt",
        "name": "SMT divergencija",
        "words": [r"\bSMT\b", r"smart money technique", r"divergen"],
        "hr": "Jedan od koreliranih parova (EURUSD/GBPUSD) napravi novi ekstrem, drugi ne.",
        "block": "families.detect_smt_sweep",
    },
    {
        "key": "crt",
        "name": "Candle Range Theory (CRT)",
        "words": [r"candle range theory", r"\bCRT\b"],
        "hr": "Svijeća 2 probije high/low svijeće 1 i zatvori unutra → cilj druga strana svijeće 1.",
        "block": "families.detect_crt / mentors.detect_crt_cisd",
    },
    {
        "key": "fractal",
        "name": "Fraktalni model (usklađivanje TF-ova)",
        "words": [r"fractal", r"fraktal", r"timeframe alignment"],
        "hr": "Isti obrazac na višem TF-u daje smjer, na nižem ulaz.",
        "block": "mentors.detect_crt_cisd",
    },
    {
        "key": "turtle_soup",
        "name": "Turtle soup",
        "words": [r"turtle soup"],
        "hr": "Lažni proboj 20-barnog ekstrema i povratak (ulaz suprotno).",
        "block": "families.detect_turtle_soup",
    },
    {
        "key": "mmxm",
        "name": "Market maker buy/sell model (MMXM)",
        "words": [r"\bMMXM", r"\bMMBM", r"\bMMSM", r"market maker (buy|sell) model", r"smart money reversal"],
        "hr": "Cijena 'prodaje' do HTF likvidnosti, okret (MSS) i povratak do ishodišta prodajnog niza.",
        "block": "mentors.detect_ict2022 target=origin",
    },
    {
        "key": "pdhl",
        "name": "High/low prethodnog dana",
        "words": [r"previous day('s)? (high|low)", r"\bPD[HL]\b", r"jučeraš\w* (high|low|vrh|dno)"],
        "hr": "Najbliža očita likvidnost dana.",
        "block": "features.prev_day_hl",
    },
    {
        "key": "asia",
        "name": "Azijski raspon",
        "words": [r"asia(n)? (range|session|high|low)", r"azij"],
        "hr": "Raspon 19–24 h NY; London ga često uzme prije pravog pomaka.",
        "block": "features.session_range",
    },
    {
        "key": "daily_bias",
        "name": "Dnevni bias / draw on liquidity",
        "words": [r"daily bias", r"draw on liquidity", r"\bDOL\b", r"htf bias", r"dnevn\w* bias"],
        "hr": "Smjer dana iz višeg TF-a: gdje je sljedeća likvidnost.",
        "block": "registry.apply_filters f_dbias / Context.bias",
    },
    {
        "key": "eq_hl",
        "name": "Jednaki vrhovi/dna",
        "words": [r"equal (highs|lows)", r"relative equal", r"\bEQ[HL]"],
        "hr": "Dva slična vrha/dna — nakupljeni stopovi.",
        "block": None,
    },
    {
        "key": "ipda",
        "name": "IPDA rasponi (20/40/60 dana)",
        "words": [r"\bIPDA"],
        "hr": "Rasponi zadnjih 20/40/60 dana kao HTF likvidnost.",
        "block": None,
    },
    {
        "key": "opening_gap",
        "name": "NDOG / NWOG",
        "words": [r"\bNDOG", r"\bNWOG", r"opening gap"],
        "hr": "Rupa između zatvaranja i otvaranja dana/tjedna.",
        "block": None,
    },
    {
        "key": "cbdr",
        "name": "CBDR",
        "words": [r"\bCBDR", r"central bank dealers? range"],
        "hr": "Raspon 14–20 h NY; projekcije dnevnog high/low.",
        "block": None,
    },
    {
        "key": "orb",
        "name": "Opening range breakout",
        "words": [r"opening range", r"\bORB\b"],
        "hr": "Raspon prvih minuta sesije i proboj ili smjer prve svijeće.",
        "block": "families.detect_orb2",
    },
    {
        "key": "ict2022",
        "name": "ICT 2022 Mentorship model",
        "words": [r"2022 (mentorship )?model", r"2022 mentorship"],
        "hr": "Sweep → pomak s MSS-om → ulaz u FVG u killzoni.",
        "block": "mentors.detect_ict2022",
    },
    {
        "key": "orderflow",
        "name": "Orderflow / delta",
        "words": [r"order ?flow", r"\bdelta\b", r"\bCVD\b", r"footprint"],
        "hr": "Neto kupnja/prodaja agresora; u repou samo za kripto (Binance volumen).",
        "block": "families.detect_cvd_div / delta_climax",
    },
    {
        "key": "london",
        "name": "London sesija",
        "words": [r"\blondon\b", r"londonsk"],
        "hr": "02–05 h NY.",
        "block": "SESSIONS['london']",
    },
    {
        "key": "new_york",
        "name": "New York sesija",
        "words": [r"new york", r"\bNY\b", r"njujor"],
        "hr": "07–11 h NY.",
        "block": "SESSIONS['ny_am']",
    },
    # ---- other (non-ICT) strategies seen in trading videos / X posts
    {
        "key": "rsi",
        "name": "RSI",
        "words": [r"\bRSI\b", r"relative strength index", r"overbought", r"oversold", r"prekuplj", r"preprodan"],
        "hr": "Oscilator 0–100; ispod 30 preprodano, iznad 70 prekupljeno.",
        "block": "mentors.detect_rsi_rev",
    },
    {
        "key": "macd",
        "name": "MACD",
        "words": [r"\bMACD"],
        "hr": "Razlika EMA 12 i 26 i njezina signalna linija.",
        "block": "mentors.detect_macd_cross",
    },
    {
        "key": "ma",
        "name": "Pomični prosjeci (MA/EMA)",
        "words": [
            r"moving average",
            r"\bEMA\s?\d*",
            r"\bSMA\s?\d*",
            r"golden cross",
            r"death cross",
            r"pomičn\w* prosje",
        ],
        "hr": "Presjek bržeg i sporijeg prosjeka = promjena trenda.",
        "block": "families.detect_ma_cross",
    },
    {
        "key": "bollinger",
        "name": "Bollinger pojasevi",
        "words": [r"bollinger"],
        "hr": "Prosjek ± 2 standardne devijacije; povratak prema sredini.",
        "block": "families.detect_bollinger",
    },
    {
        "key": "breakout",
        "name": "Proboj raspona / kanala",
        "words": [r"breakout", r"break out", r"proboj", r"donchian", r"range break"],
        "hr": "Ulaz kad cijena zatvori iznad/ispod raspona ili kanala.",
        "block": "families.detect_donchian / detect_asia_breakout / detect_nr7",
    },
    {
        "key": "squeeze",
        "name": "Kompresija volatilnosti (NR7, squeeze)",
        "words": [r"\bNR7", r"narrow range", r"squeeze", r"inside bar"],
        "hr": "Najuži raspon u N svijeća → proboj.",
        "block": "families.detect_nr7",
    },
    {
        "key": "mean_reversion",
        "name": "Povratak prema prosjeku",
        "words": [r"mean reversion", r"fade", r"povrat\w* (na|prema) prosje"],
        "hr": "Kupnja nakon jakog pada / prodaja nakon jakog rasta.",
        "block": "families.detect_daily_mr",
    },
    {
        "key": "momentum",
        "name": "Momentum / trend following",
        "words": [r"momentum", r"trend follow", r"prati\w* trend"],
        "hr": "Smjer zadnjih N dana se nastavlja.",
        "block": "families.detect_tsmom",
    },
    {
        "key": "support_resistance",
        "name": "Podrška / otpor",
        "words": [r"support", r"resistance", r"podršk", r"otpor"],
        "hr": "Razine gdje je cijena ranije reagirala.",
        "block": "features.SwingBook (swingovi)",
    },
    {
        "key": "supply_demand",
        "name": "Supply / demand zone",
        "words": [r"supply", r"demand zone", r"zone ponude", r"potražnj"],
        "hr": "Zona snažnog odlaska cijene (slično order blocku).",
        "block": None,
    },
    {
        "key": "trendline",
        "name": "Trend linija",
        "words": [r"trend ?line", r"trend linij"],
        "hr": "Linija kroz dna/vrhove; proboj = signal.",
        "block": None,
    },
    {
        "key": "fibonacci",
        "name": "Fibonacci",
        "words": [r"fibonacci", r"\bfib\b"],
        "hr": "Razine povlačenja 38,2/50/61,8/78,6 %.",
        "block": "mentors.detect_ict2022 entry=ote (61,8–79 %)",
    },
    {
        "key": "vwap",
        "name": "VWAP",
        "words": [r"\bVWAP"],
        "hr": "Cijena prosječno ponderirana volumenom.",
        "block": None,
    },
    {
        "key": "wyckoff",
        "name": "Wyckoff (spring/upthrust)",
        "words": [r"wyckoff", r"\bspring\b", r"upthrust"],
        "hr": "Lažni proboj dna raspona (spring) i povratak.",
        "block": "families.detect_turtle_soup (aproksimacija)",
    },
    {
        "key": "elliott",
        "name": "Elliott valovi",
        "words": [r"elliott", r"wave [1-5]"],
        "hr": "Struktura 5 valova u trendu i 3 u korekciji.",
        "block": None,
    },
    {
        "key": "harmonic",
        "name": "Harmonijski uzorci",
        "words": [r"harmonic", r"gartley", r"butterfly pattern"],
        "hr": "Fibonacci uzorci XABCD.",
        "block": None,
    },
    {
        "key": "candle_patterns",
        "name": "Svijećni uzorci",
        "words": [r"engulfing", r"pin ?bar", r"hammer", r"doji", r"shooting star"],
        "hr": "Uzorci jedne ili dvije svijeće (engulfing, pin bar).",
        "block": None,
    },
]
CONCEPT_BY_KEY = {c["key"]: c for c in CONCEPTS}
_RX = {c["key"]: re.compile("|".join(c["words"]), re.I) for c in CONCEPTS}

# Traders the user asked the lab to follow. URLs are SEARCH links (we do not guess channel handles).
DEFAULT_SOURCES = [
    (
        "ICT (Inner Circle Trader)",
        "youtube",
        "ICT — izvorni autor većine pojmova (FVG, OTE, Silver Bullet, 2022 model).",
    ),
    ("ApolloMMXM", "youtube", "MMXM / market maker modeli — dodaj transkript videa."),
    ("MMXM Trader", "youtube", "MMXM / smart money reversal — dodaj transkript videa."),
    ("Sir Pickle", "youtube", "Strategija nepoznata labu dok ne dodaš transkript ili bilješke."),
    ("TTrades", "youtube", "Fraktalni model / CRT (provjeri transkriptom)."),
    ("Smart Money Balkan", "youtube", "Strategija nepoznata labu dok ne dodaš transkript ili bilješke."),
]


def search_url(name: str, platform: str) -> str:
    from urllib.parse import quote_plus

    if platform == "x":
        return f"https://x.com/search?q={quote_plus(name)}"
    return f"https://www.youtube.com/results?search_query={quote_plus(name)}"


# Built-in summaries of *publicly described* models (our wording, not transcripts) so the lab has a starting set.
BUILTIN_DOCS = [
    (
        "ICT (Inner Circle Trader)",
        "ICT 2022 Mentorship model (sažetak javno opisanog modela)",
        "2022 mentorship model: in the New York or London killzone wait for a liquidity sweep of buy side or sell side "
        "liquidity (previous day high/low, Asian range or old swing), then displacement that creates a "
        "market structure shift (MSS) and leaves a fair value gap (FVG). Entry on the return into the FVG or "
        "OTE 62-79 %, stop beyond the sweep, target the opposite liquidity. Daily bias / draw on liquidity first.",
    ),
    (
        "ICT (Inner Circle Trader)",
        "Silver Bullet (sažetak)",
        "Silver bullet: one hour windows 10-11 New York (also 3-4 and 14-15). After a liquidity sweep, the first fair "
        "value gap in the window toward the draw on liquidity is the entry.",
    ),
    (
        "ICT (Inner Circle Trader)",
        "Power of 3 / Judas swing (sažetak)",
        "Power of three AMD: accumulation in Asia, manipulation (Judas swing) at London open above or below "
        "the midnight open, then distribution in the direction of the daily bias toward previous day high or low.",
    ),
    (
        "ICT (Inner Circle Trader)",
        "Turtle soup i SMT (sažetak)",
        "Turtle soup: false break of an old high or low (liquidity sweep) and reversal. SMT divergence: EURUSD makes a "
        "lower low while GBPUSD does not.",
    ),
    (
        "ApolloMMXM",
        "MMXM — market maker buy/sell model (sažetak javnog pojma, NE transkript)",
        "Market maker sell model / buy model MMXM: price runs from the origin into higher timeframe liquidity, a smart "
        "money reversal with market structure shift appears, and price returns to the origin of the move. Entries on "
        "FVG or OTE after the MSS.",
    ),
    (
        "TTrades",
        "Fraktalni model / CRT (pretpostavka — provjeri transkriptom)",
        "Fractal model with candle range theory CRT: a higher timeframe candle sweeps the previous candle high or low, "
        "lower timeframe shows CISD change in state of delivery, target the other side of the previous candle range.",
    ),
]


# ---------------------------------------------------------------- extraction
def find_concepts(text: str) -> list[str]:
    return [k for k, rx in _RX.items() if rx.search(text or "")]


EXTRACT_SYSTEM = (
    "You read trading-education material (video transcript, X/Twitter post, or a chart screenshot) and write down the "
    'strategy it teaches. Answer ONLY with JSON: {"concepts": [keys], "writeup": "..."}. concepts: only keys '
    "from this list that the material actually teaches or uses: KEYS. writeup: in Croatian, 4-10 short lines: "
    "market/timeframe, conditions, entry, stop, target, session, what is unclear or missing to code it. Do not invent "
    "rules the material does not state; write 'nije navedeno' instead. No profit claims."
)


def _claude_client():
    s = get_settings()
    if not s.anthropic_api_key:
        return None, s
    import anthropic

    return anthropic.Anthropic(api_key=s.anthropic_api_key), s


def claude_extract(db: Session, text: str = "", image: tuple[bytes, str] | None = None) -> dict:
    """Optional Claude reading of a transcript/post/screenshot -> {"concepts": [...known keys], "writeup": str}.
    Returns {} without a key, over the daily budget, or on any error (the deterministic path still works)."""
    client, s = _claude_client()
    if client is None or (not text.strip() and image is None):
        return {}
    from app.services.ai import tokens_used_today

    if tokens_used_today(db) >= s.ai_daily_token_budget:
        return {}
    try:
        import base64

        content: list[dict] = []
        if image is not None:
            content.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": image[1], "data": base64.b64encode(image[0]).decode()},
                }
            )
        content.append({"type": "text", "text": text[:15000] or "Analiza je na slici."})
        resp = client.messages.create(
            model=s.anthropic_model,
            max_tokens=900,
            system=EXTRACT_SYSTEM.replace("KEYS", ", ".join(CONCEPT_BY_KEY)),
            messages=[{"role": "user", "content": content}],
        )
        raw = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        m = re.search(r"\{.*\}", raw, re.S)
        got = json.loads(m.group(0)) if m else {}
        return {
            "concepts": [k for k in got.get("concepts", []) if isinstance(k, str) and k in CONCEPT_BY_KEY],
            "writeup": str(got.get("writeup", ""))[:4000],
        }
    except Exception as exc:  # any API/parse failure -> deterministic extraction only
        print(f"[knowledge] claude extraction skipped: {exc.__class__.__name__}")
        return {}


def writeup_from_concepts(concepts: list[str]) -> str:
    """Deterministic write-up: which building blocks the material uses and what the lab will test."""
    if not concepts:
        return "Nisu prepoznati pojmovi iz rječnika. Dodaj transkript s više detalja (ulaz, stop, cilj, sesija)."
    lines = [f"• {CONCEPT_BY_KEY[k]['name']}: {CONCEPT_BY_KEY[k]['hr']}" for k in concepts]
    miss = missing_blocks(concepts)
    if miss:
        lines.append("Nema još koda za: " + ", ".join(miss) + " (ti dijelovi se ne testiraju).")
    return "\n".join(lines)


def _sessions(cs: set[str]) -> list[str]:
    out = []
    if "new_york" in cs or "silver_bullet" in cs:
        out.append("ny_am")
    if "london" in cs or "judas" in cs:
        out.append("london")
    return out or ["ny_am", "london"]


def ideas_from_concepts(concepts: list[str]) -> list[dict]:
    """Map a concept set to testable ideas: (family, registry params grid, title, rules). Deterministic templates."""
    cs = set(concepts)
    ideas: list[dict] = []
    grid: list[dict[str, Any]]
    sess = _sessions(cs)
    liqs = [x for x, c in (("pdhl", "pdhl"), ("asia", "asia")) if c in cs] or ["swing"]
    dbias = [False, True] if "daily_bias" in cs else [False]

    def add(family: str, title: str, grid: list[dict], used: set[str]) -> None:
        ideas.append({"family": family, "title": title, "grid": grid, "concepts": sorted(used & cs)})

    if ("sweep" in cs or "liquidity" in cs) and ({"mss", "displacement"} & cs) and "fvg" in cs or "ict2022" in cs:
        entries = ["fvg", "ce"] + (["ote"] if "ote" in cs else [])
        grid = [
            dict(tf="M5", session=s, liq=lq, entry=e, htf="none", exit=x, be=False, **({"f_dbias": True} if f else {}))
            for s in sess
            for lq in liqs
            for e in entries
            for x in ("rr2", "liq")
            for f in dbias
        ]
        add(
            "ict2022",
            "Sweep → MSS s FVG-om → ulaz (ICT 2022 model)",
            grid,
            {"sweep", "liquidity", "mss", "displacement", "fvg", "ote", "ict2022", "daily_bias", "pdhl", "asia"},
        )
    elif "ote" in cs and ({"mss", "displacement", "sweep"} & cs):
        grid = [
            dict(tf=tf, session=s, liq="swing", entry="ote", htf="none", exit=x, be=False)
            for tf in ("M5", "M15")
            for s in sess
            for x in ("rr2", "liq")
        ]
        add("ict2022", "OTE 70,5 % nakon pomaka", grid, {"ote", "mss", "displacement", "sweep"})
    if "mmxm" in cs:
        grid = [
            dict(tf="M15", session="all", liq=lq, entry=e, htf=h, target="origin", exit="htf_liq", be=False)
            for lq in ("H1", "H4")
            for e in ("fvg", "ote")
            for h in ("none", "D")
        ]
        add("ict2022", "MMXM: HTF likvidnost → okret → cilj ishodište", grid, {"mmxm", "mss", "fvg", "ote"})
    if "judas" in cs or ("midnight_open" in cs and "sweep" in cs):
        grid = [
            dict(tf="M15", window=w, bias=b, exit=x, be=False)
            for w in ("london", "both")
            for b in ("none", "D")
            for x in ("rr2", "time")
        ]
        add("judas", "Judas swing preko ponoćnog opena", grid, {"judas", "midnight_open", "asia", "london"})
    if "po3" in cs:
        grid = [
            dict(tf="M15", window=w, bias=b, target="pdhl", exit="range", be=False)
            for w in ("london", "ny_am", "both")
            for b in ("D", "pd")
        ]
        add("judas", "Power of 3 (AMD): cilj high/low prethodnog dana", grid, {"po3", "asia", "daily_bias"})
    if "silver_bullet" in cs:
        grid = [
            dict(tf="M5", htf=h, window=w, exit=x, be=False)
            for h in ("none", "H1")
            for w in ("sb_am", "sb_all")
            for x in ("rr2", "liq")
        ]
        add("silver_bullet", "Silver Bullet", grid, {"silver_bullet", "fvg", "sweep"})
    if "crt" in cs or "fractal" in cs:
        if "cisd" in cs or "fractal" in cs:
            grid = [
                dict(tf=tf, htf_c=h, session=s, exit=x, be=False)
                for tf in ("M5", "M15")
                for h in ("H1", "H4")
                for s in ("all", "zg")
                for x in ("crt", "rr2")
            ]
            add("crt_cisd", "CRT + CISD (fraktalni model)", grid, {"crt", "cisd", "fractal"})
        else:
            grid = [
                dict(tf="M15", htf_c=h, session=s, exit=x, be=False)
                for h in ("H1", "H4", "D")
                for s in ("zg", "all")
                for x in ("crt", "rr2")
            ]
            add("crt", "Candle Range Theory", grid, {"crt"})
    if "turtle_soup" in cs:
        grid = [
            dict(tf=tf, session=s, exit=x, be=False)
            for tf in ("M15", "H1")
            for s in ("zg", "all")
            for x in ("rr2", "liq")
        ]
        add("turtle_soup", "Turtle soup", grid, {"turtle_soup", "sweep"})
    if "smt" in cs and ("sweep" in cs or "liquidity" in cs):
        grid = [
            dict(tf=tf, htf="H1", session=s, exit=x, be=False)
            for tf in ("M5", "M15")
            for s in ("zg", "all")
            for x in ("rr2", "liq")
        ]
        add("smt_sweep", "SMT divergencija + sweep", grid, {"smt", "sweep"})
    if "asia" in cs and "sweep" in cs and "judas" not in cs:
        grid = [
            dict(tf=tf, htf=h, session=s, exit=x, be=False)
            for tf in ("M5", "M15")
            for h in ("none", "H4")
            for s in ("london", "zg")
            for x in ("rr2", "liq")
        ]
        add("asia_sweep", "Sweep azijskog raspona", grid, {"asia", "sweep"})
    if "pdhl" in cs and "sweep" in cs:
        grid = [
            dict(tf=tf, htf=h, session=s, exit=x, be=False)
            for tf in ("M5", "M15")
            for h in ("none", "H4")
            for s in ("zg", "ny_am")
            for x in ("rr2", "liq")
        ]
        add("pdhl_sweep", "Sweep high/low prethodnog dana", grid, {"pdhl", "sweep"})
    if "quarterly" in cs:
        grid = [
            dict(tf=tf, model=m, entry=e, exit=x, be=False)
            for tf in ("M5", "M15")
            for m in ("ny_am", "london")
            for e in ("true_open", "cisd")
            for x in ("range", "rr2")
        ]
        add("quarterly", "Quarterly theory", grid, {"quarterly"})
    if "orb" in cs:
        grid = [
            dict(tf="M5", session=s, rule=r, range_min=m, stop="range", exit=x, be=False)
            for s in ("ny_open", "london")
            for r in ("first_candle", "breakout")
            for m in (5, 15)
            for x in ("rr2", "time")
        ]
        add("orb2", "Opening range breakout", grid, {"orb"})
    # ---- non-ICT strategies
    tfs = ["H1", "H4"]
    if "rsi" in cs:
        grid = [
            dict(tf=tf, lo=lo, hi=100 - lo, trend=t, exit=x, be=False)
            for tf in tfs
            for lo in (30, 20)
            for t in ("none", "sma200")
            for x in ("rr2", "rr1.5")
        ]
        add("rsi_rev", "RSI povratak iz prekupljenosti/preprodanosti", grid, {"rsi", "mean_reversion"})
    if "macd" in cs:
        grid = [dict(tf=tf, zero=z, exit=x, be=False) for tf in tfs for z in (False, True) for x in ("rr2", "trail")]
        add("macd_cross", "MACD presjek", grid, {"macd", "momentum"})
    if "ma" in cs:
        grid = [
            dict(tf=tf, fast=f, slow=sl, exit="trail", be=False)
            for tf in ("H4", "D")
            for f, sl in ((10, 50), (20, 100), (50, 200))
        ]
        add("ma_cross", "Presjek pomičnih prosjeka", grid, {"ma", "momentum"})
    if "bollinger" in cs:
        grid = [
            dict(tf=tf, z=z, session=s, exit=x, be=False)
            for tf in ("M15", "H1")
            for z in (2.0, 2.5)
            for s in ("zg", "all")
            for x in ("mid", "rr1.5")
        ]
        add("bollinger", "Bollinger povratak prema sredini", grid, {"bollinger", "mean_reversion"})
    if "breakout" in cs:
        grid = [
            dict(tf=tf, n=n, htf=h, exit=x, be=False)
            for tf in ("H1", "H4")
            for n in (20, 55)
            for h in ("none", "D")
            for x in ("rr3", "trail")
        ]
        add("donchian", "Proboj kanala (Donchian)", grid, {"breakout", "support_resistance"})
        if "asia" in cs or "london" in cs:
            grid = [
                dict(tf="M15", stop=st, exit=x, be=False) for st in ("opposite", "mid") for x in ("rr1", "rr2", "time")
            ]
            add("asia_breakout", "London proboj azijskog raspona", grid, {"breakout", "asia", "london"})
    if "squeeze" in cs:
        grid = [
            dict(tf=tf, htf_c=hc, htf=h, exit=x, be=False)
            for tf, hc in (("M15", "H4"), ("H1", "D"))
            for h in ("none", "D")
            for x in ("rr2", "trail")
        ]
        add("nr7", "Kompresija volatilnosti (NR7) i proboj", grid, {"squeeze", "breakout"})
    if "mean_reversion" in cs and "rsi" not in cs and "bollinger" not in cs:
        grid = [
            dict(n=n, filter=f, hold=h, exit="time", be=False)
            for n in (3, 5)
            for f in ("none", "sma200")
            for h in (2, 5)
        ]
        add("daily_mr", "Dnevni povratak prema prosjeku", grid, {"mean_reversion"})
    if "momentum" in cs and not ({"ma", "macd"} & cs):
        grid = [dict(lookback=lb, hold=h, exit="time", be=False) for lb in (20, 60, 120) for h in (3, 5)]
        add("tsmom", "Vremenski momentum (dnevni)", grid, {"momentum"})
    if "wyckoff" in cs and "turtle_soup" not in cs:
        grid = [dict(tf=tf, session="all", exit=x, be=False) for tf in ("M15", "H1") for x in ("rr2", "liq")]
        add("turtle_soup", "Wyckoff spring/upthrust (aproksimacija: lažni proboj)", grid, {"wyckoff", "sweep"})
    return ideas


def missing_blocks(concepts: list[str]) -> list[str]:
    return [CONCEPT_BY_KEY[k]["name"] for k in concepts if CONCEPT_BY_KEY[k]["block"] is None]


def _idea_key(family: str, grid: list[dict]) -> str:
    return family + "-" + hashlib.sha1(json.dumps(grid, sort_keys=True).encode()).hexdigest()[:12]


def _rules(family: str, title: str, concepts: list[str], n: int) -> list[str]:
    from engine.strategies.registry import FAMILIES as REG

    out = [title + ".", REG[family].description + "."]
    out += [f"{CONCEPT_BY_KEY[k]['name']}: {CONCEPT_BY_KEY[k]['hr']}" for k in concepts]
    out.append(f"Testira se {n} varijanti (sesija, likvidnost, ulaz, izlaz, filtar dnevnog biasa) prema protokolu.")
    return out


# ---------------------------------------------------------------- documents and sources
def ensure_seed(db: Session) -> None:
    if db.scalar(select(KnowledgeSource).limit(1)) is not None:
        return
    srcs = {}
    for name, plat, note in DEFAULT_SOURCES:
        s = KnowledgeSource(name=name, platform=plat, url=search_url(name, plat), note=note)
        db.add(s)
        srcs[name] = s
    db.flush()
    for author, title, text in BUILTIN_DOCS:
        add_doc(db, title=title, text=text, kind="builtin", author=author, source_id=srcs[author].id, commit=False)
    db.commit()


def add_doc(
    db: Session,
    *,
    title: str,
    text: str,
    kind: str,
    author: str | None = None,
    url: str | None = None,
    source_id: int | None = None,
    published_at: datetime | None = None,
    use_claude: bool = True,
    commit: bool = True,
    image: tuple[bytes, str] | None = None,
) -> dict:
    concepts = find_concepts(f"{title}\n{text}")
    ai: dict = {}
    if image is not None or (use_claude and kind in ("transcript", "post", "note")):
        ai = claude_extract(db, text, image)
    concepts = [k for k in CONCEPT_BY_KEY if k in set(concepts) | set(ai.get("concepts", []))]
    writeup = ai.get("writeup") or writeup_from_concepts(concepts)
    if ai.get("writeup"):
        writeup += "\n(raspisao Claude iz materijala; pravila testira lab)"
    doc = KnowledgeDoc(
        title=title[:300],
        text=text,
        kind=kind,
        author=author,
        url=url,
        source_id=source_id,
        concepts=concepts,
        published_at=published_at,
        writeup=writeup,
    )
    db.add(doc)
    db.flush()
    new_ideas = []
    for it in ideas_from_concepts(concepts):
        key = _idea_key(it["family"], it["grid"])
        if db.scalar(select(StrategyIdea).where(StrategyIdea.key == key)) is not None:
            continue
        idea = StrategyIdea(
            doc_id=doc.id,
            key=key,
            title=it["title"],
            family=it["family"],
            concepts=it["concepts"],
            grid=it["grid"],
            rules=_rules(it["family"], it["title"], it["concepts"], len(it["grid"])),
            status="queued",
            results={},
        )
        db.add(idea)
        new_ideas.append(it["title"])
    if commit:
        db.commit()
    return {
        "id": doc.id,
        "concepts": [CONCEPT_BY_KEY[k]["name"] for k in concepts],
        "new_ideas": new_ideas,
        "missing_blocks": missing_blocks(concepts),
        "writeup": writeup,
        "claude": bool(ai),
    }


def parse_upload(name: str, raw: str) -> str:
    """Plain text from .txt / .srt / .vtt (timestamps and cue numbers removed)."""
    if name.lower().endswith((".srt", ".vtt")):
        lines = []
        for ln in raw.splitlines():
            s = ln.strip()
            if not s or s.isdigit() or "-->" in s or s.upper().startswith("WEBVTT"):
                continue
            lines.append(re.sub(r"<[^>]+>", "", s))
        return " ".join(lines)
    return raw


# ---------------------------------------------------------------- official YouTube Data API (metadata only)
def fetch_youtube(db: Session, client=None) -> dict:
    """New public videos of followed YouTube sources: title + description via the official API (no scraping, no
    transcripts). Needs YOUTUBE_API_KEY; without it nothing is fetched."""
    import httpx

    key = get_settings().youtube_api_key
    if not key:
        return {"status": "no_key", "added": 0}
    c = client or httpx.Client(timeout=20)
    added = 0
    since = (datetime.now(UTC) - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for src in db.scalars(select(KnowledgeSource).where(KnowledgeSource.active, KnowledgeSource.platform == "youtube")):
        params: dict[str, Any] = {
            "part": "snippet",
            "type": "video",
            "order": "date",
            "maxResults": 5,
            "publishedAfter": since,
            "key": key,
        }
        m = re.search(r"/channel/(UC[\w-]{20,})", src.url or "")
        if m:
            params["channelId"] = m.group(1)
        else:
            params["q"] = src.name
        try:
            r = c.get("https://www.googleapis.com/youtube/v3/search", params=params)
            r.raise_for_status()
            items = r.json().get("items", [])
        except Exception as exc:
            print(f"[knowledge] youtube {src.name}: {exc.__class__.__name__}")
            continue
        for it in items:
            vid = (it.get("id") or {}).get("videoId")
            sn = it.get("snippet") or {}
            if not vid:
                continue
            url = f"https://www.youtube.com/watch?v={vid}"
            if db.scalar(select(KnowledgeDoc).where(KnowledgeDoc.url == url)) is not None:
                continue
            pub = None
            with contextlib.suppress(ValueError):
                pub = datetime.fromisoformat(sn.get("publishedAt", "").replace("Z", "+00:00"))
            add_doc(
                db,
                title=sn.get("title", "video"),
                text=sn.get("description", ""),
                kind="description",
                author=sn.get("channelTitle") or src.name,
                url=url,
                source_id=src.id,
                published_at=pub,
                use_claude=False,
            )
            added += 1
    return {"status": "ok", "added": added}


def youtube_id(url: str) -> str | None:
    m = re.search(r"(?:v=|youtu\.be/|/shorts/|/live/|/embed/)([\w-]{11})", url or "")
    return m.group(1) if m else None


def youtube_meta(url: str, client=None) -> dict | None:
    """Public title/description/channel of one video via the official API (videos.list). None without a key."""
    import httpx

    key, vid = get_settings().youtube_api_key, youtube_id(url)
    if not key or not vid:
        return None
    c = client or httpx.Client(timeout=20)
    try:
        r = c.get("https://www.googleapis.com/youtube/v3/videos", params={"part": "snippet", "id": vid, "key": key})
        r.raise_for_status()
        items = r.json().get("items", [])
    except Exception:
        return None
    if not items:
        return None
    sn = items[0].get("snippet") or {}
    return {"title": sn.get("title", ""), "description": sn.get("description", ""), "channel": sn.get("channelTitle")}


# ---------------------------------------------------------------- testing
def _contexts():
    from app.services.backtest_lab import contexts
    from lab import splits

    return contexts(tuple(splits.SEARCH_YEARS))


def test_variant(ctxs, family: str, params: dict) -> dict:
    from engine.simulator import simulate
    from engine.stats import p_value_positive_mean
    from engine.strategies.registry import StrategyConfig, generate_signals
    from lab import splits

    cfg = StrategyConfig(family, params)
    cells: dict[str, dict] = {}
    allr: list[float] = []
    for sym, ctx in ctxs.items():
        b = ctx.bars[cfg.entry_tf]
        trades, _ = simulate(b, generate_signals(ctx, cfg), ctx.cost)
        per: dict[str, list[float]] = {"train": [], "val": []}
        for t in trades:
            p = splits.period_of(int(b.t[t.signal.i]))
            if p in per:
                per[p].append(float(t.r))
            elif p == "test":
                raise RuntimeError("test-period trade in the knowledge lab")
        for p, rs in per.items():
            a = np.array(rs)
            cells[f"{sym}/{p}"] = {
                "n": len(rs),
                "mean_r": round(float(a.mean()), 3) if len(a) else None,
                "win": round(float((a > 0).mean()), 3) if len(a) else None,
            }
            allr += rs
    a = np.array(allr)
    ok = all(c["n"] >= MIN_N and (c["mean_r"] or 0) > 0 for c in cells.values())
    return {
        "params": params,
        "config_id": cfg.id,
        "cells": cells,
        "n": len(allr),
        "mean_r": round(float(a.mean()), 3) if len(a) else None,
        "win": round(float((a > 0).mean()), 3) if len(a) else None,
        "p": float(p_value_positive_mean(a)) if len(a) >= 2 else 1.0,
        "cells_ok": ok,
    }


def _fdr(db: Session) -> None:
    """BH-FDR over every variant ever tested here; an idea passes only if one of its variants passes both gates."""
    from engine.stats import benjamini_hochberg

    ideas = list(db.scalars(select(StrategyIdea).where(StrategyIdea.status.in_(("rejected", "passed")))))
    flat = [(idea, v) for idea in ideas for v in idea.results.get("variants", [])]
    if not flat:
        return
    reject, _ = benjamini_hochberg([v["p"] for _, v in flat], FDR_Q)
    passed: dict[int, list] = {}
    for (idea, v), r in zip(flat, reject, strict=True):
        v["fdr_ok"] = bool(r)
        if r and v["cells_ok"]:
            passed.setdefault(idea.id, []).append(v)
    for idea in ideas:
        res = dict(idea.results)
        res["variants"] = list(res.get("variants", []))
        res["n_tested_total"] = len(flat)
        good = passed.get(idea.id, [])
        res["passed_variants"] = [v["config_id"] for v in good]
        idea.status = "passed" if good else "rejected"
        idea.results = res
    db.commit()


def process_queue(db: Session, max_ideas: int = 3, ctxs=None) -> dict:
    """Worker: backtest queued ideas (all variants), then re-apply BH-FDR over everything tested so far."""
    ideas = list(
        db.scalars(
            select(StrategyIdea).where(StrategyIdea.status == "queued").order_by(StrategyIdea.id).limit(max_ideas)
        )
    )
    if not ideas:
        return {"tested": 0}
    try:
        ctxs = ctxs or _contexts()
    except Exception as exc:  # HistData not mounted
        for idea in ideas:
            idea.results = {"error": f"HistData nije dostupan ({exc.__class__.__name__})"}
        db.commit()
        return {"tested": 0, "error": str(exc)}
    done = 0
    for idea in ideas:
        idea.status = "running"
        db.commit()
        try:
            variants = [test_variant(ctxs, idea.family, p) for p in idea.grid]
            variants.sort(  # enough trades in every cell first, then the mean R (a 6-trade variant is not "best")
                key=lambda v: (
                    not v["cells_ok"],
                    min(c["n"] for c in v["cells"].values()) < MIN_N,
                    -(v["mean_r"] if v["mean_r"] is not None else -9),
                )
            )
            best = variants[0] if variants else None
            idea.results = {"variants": variants, "best": best, "symbols": list(ctxs)}
            idea.status = "rejected"
        except Exception as exc:
            idea.status = "error"
            idea.results = {"error": f"{exc.__class__.__name__}: {exc}"[:300]}
        idea.tested_at = datetime.now(UTC)
        db.commit()
        done += 1
    _fdr(db)
    return {"tested": done}


# ---------------------------------------------------------------- views and report
STATUS_HR = {
    "queued": "čeka backtest",
    "running": "testira se",
    "rejected": "odbačeno (ne prolazi kriterije)",
    "passed": "prošlo filtar — NEPOTVRĐENO",
    "error": "greška",
}


def _idea_view(i: StrategyIdea) -> dict:
    best = (i.results or {}).get("best")
    return {
        "id": i.id,
        "title": i.title,
        "family": i.family,
        "concepts": [CONCEPT_BY_KEY[k]["name"] for k in i.concepts if k in CONCEPT_BY_KEY],
        "rules": i.rules,
        "n_variants": len(i.grid),
        "status": i.status,
        "status_hr": STATUS_HR.get(i.status, i.status),
        "best": best,
        "passed_variants": (i.results or {}).get("passed_variants", []),
        "error": (i.results or {}).get("error"),
        "doc_id": i.doc_id,
        "created_at": i.created_at.isoformat() if i.created_at else None,
        "tested_at": i.tested_at.isoformat() if i.tested_at else None,
    }


def dictionary(db: Session) -> list[dict]:
    docs = list(db.scalars(select(KnowledgeDoc)))
    out = []
    for c in CONCEPTS:
        authors = sorted({d.author or "nepoznat" for d in docs if c["key"] in (d.concepts or [])})
        n = len(authors)
        out.append(
            {
                "key": c["key"],
                "name": c["name"],
                "hr": c["hr"],
                "block": c["block"],
                "authors": authors,
                "status": "usuglašeno" if n >= 2 else ("jedan izvor" if n == 1 else "nije viđeno"),
            }
        )
    return out


def overview(db: Session) -> dict:
    ensure_seed(db)
    srcs = list(db.scalars(select(KnowledgeSource).order_by(KnowledgeSource.id)))
    docs = list(db.scalars(select(KnowledgeDoc).order_by(KnowledgeDoc.created_at.desc()).limit(100)))
    ideas = list(db.scalars(select(StrategyIdea).order_by(StrategyIdea.id.desc())))
    by_src: dict[int | None, int] = {}
    for d in db.scalars(select(KnowledgeDoc)):
        by_src[d.source_id] = by_src.get(d.source_id, 0) + 1
    return {
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "platform": s.platform,
                "url": s.url,
                "note": s.note,
                "active": s.active,
                "docs": by_src.get(s.id, 0),
            }
            for s in srcs
        ],
        "docs": [
            {
                "id": d.id,
                "title": d.title,
                "author": d.author,
                "url": d.url,
                "kind": d.kind,
                "concepts": [CONCEPT_BY_KEY[k]["name"] for k in (d.concepts or []) if k in CONCEPT_BY_KEY],
                "missing_blocks": missing_blocks(d.concepts or []),
                "chars": len(d.text or ""),
                "writeup": d.writeup,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ],
        "ideas": [_idea_view(i) for i in ideas],
        "counts": {
            "queued": sum(1 for i in ideas if i.status in ("queued", "running")),
            "rejected": sum(1 for i in ideas if i.status == "rejected"),
            "passed": sum(1 for i in ideas if i.status == "passed"),
        },
        "youtube_api": bool(get_settings().youtube_api_key),
        "claude": bool(get_settings().anthropic_api_key),
        "report": state.get("kb_report"),
        "protocol": "EURUSD + GBPUSD, train 2022–23 / val 2024, troškovi uključeni; svaki simbol i razdoblje n ≥ 30 i "
        "Ø R > 0; BH-FDR p < 0,05 preko svih varijanti ikad testiranih ovdje. Test 2025 se ovdje ne otvara.",
        "note": "Lab ne skida YouTube/X stranice (zabranjeno uvjetima korištenja). Uči iz transkripata i bilješki "
        "koje dodaš i iz javnih opisa videa preko službenog YouTube API-ja. Ništa nije financijski savjet.",
    }


def morning_report(db: Session, notify_users: bool = True) -> dict:
    """Summary of the last 24 h, stored for the screen and pushed once in the morning."""
    since = datetime.now(UTC) - timedelta(hours=24)
    new_docs = list(db.scalars(select(KnowledgeDoc).where(KnowledgeDoc.created_at >= since)))
    tested = list(db.scalars(select(StrategyIdea).where(StrategyIdea.tested_at >= since)))
    passed = [i for i in tested if i.status == "passed"]
    best = sorted(
        (i for i in tested if (i.results or {}).get("best")),
        key=lambda i: -(i.results["best"]["mean_r"] or -9),
    )[:3]
    rep: dict[str, Any] = {
        "at": datetime.now(UTC).isoformat(),
        "new_docs": len(new_docs),
        "tested": len(tested),
        "passed": len(passed),
        "lines": [
            f"Novih videa/bilješki: {len(new_docs)}; testirano ideja: {len(tested)}; prošlo filtar: {len(passed)}.",
            *[
                f"{i.title}: najbolja varijanta Ø {i.results['best']['mean_r']:+.2f} R, "
                f"n={i.results['best']['n']} ({STATUS_HR[i.status]})"
                for i in best
            ],
            "Pravi tradeovi tek nakon dokaza: ništa se ne trguje automatski, samo signali.",
        ],
    }
    state.put("kb_report", rep)
    if notify_users and (new_docs or tested):
        from app.services.notifier import notify

        for u in db.scalars(select(User)):
            notify(
                db,
                u,
                "LAB",
                "Jutarnji izvještaj laboratorija",
                " ".join(rep["lines"][:2]) + " NEPOTVRĐENO.",
                url="/znanje",
                dedup_key=f"kb:{datetime.now(UTC).date()}",
            )
    return rep


def nightly(db: Session) -> dict:
    """Worker job: fetch new public video metadata (if API key), test queued ideas, write the report."""
    ensure_seed(db)
    yt = fetch_youtube(db)
    res = process_queue(db, max_ideas=10)
    return {"youtube": yt, **res}
