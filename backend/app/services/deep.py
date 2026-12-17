"""Dubinska analiza jednog elementa (Fundamentalna analiza → Dubinska analiza).

Tri stupa iz okvira "Makro = zašto, Opcije = gdje, Order flow = kada" + statistika razina:

* Makro (zašto): FRED prinosi i dolar, COT, ton vijesti, nadolazeće važne objave (kalendar).
* Opcije (gdje): samo besplatan javni izvor — Deribit (BTC i ETH opcije): otvorene pozicije po strikeu,
  omjer put/call, "max pain", call i put zidovi. Za ostala tržišta nema besplatnog izvora (GEX je plaćen),
  pa piše "nema podataka" umjesto izmišljanja.
* Order flow (kada): profil volumena iz svijeća (POC, VAH, VAL) i gdje je cijena u odnosu na vrijednost (AMT).
  Ako izvor nema volumen (FX), profil se računa iz vremena provedenog na cijeni i tako je i označen.
* Statistika: dnevna volatilnost, očekivani rasponi 1σ/2σ, vjerojatnost dodira razina (princip refleksije),
  vjerojatnost da cijena prvo dođe gore ili dolje (slučajni hod) i povijesna reakcija na 20-dnevne ekstreme.

Sve je NEPOTVRĐENO i informativno — nije financijski savjet. Nema izvršavanja naloga.
"""

from __future__ import annotations

import math
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Instrument, NewsItem, User
from app.services import analysis as AN
from app.services import news_desk as N
from app.services import prop as P
from app.services import quant as QS
from app.services.market import get_series
from app.services.providers.base import CandleDTO
from engine.orderflow import volume_profile

DERIBIT = "https://www.deribit.com/api/v2/public/get_book_summary_by_currency"
OPT_UNDERLYING = {"BTCUSDT": "BTC", "ETHUSDT": "ETH", "BTCUSD": "BTC", "ETHUSD": "ETH"}
HORIZONS = (("1 dan", 1), ("1 tjedan", 5), ("1 mjesec", 21), ("3 mjeseca", 63))
OPT_TTL = 1800
_opt_cache: dict[str, tuple[float, dict]] = {}
_opt_lock = threading.Lock()
_opt_bg: set[str] = set()
_opt_fail: dict[str, float] = {}
OPT_RETRY_S = 300  # after a failure a web request does not wait on Deribit again for 5 minutes


def _refresh_options(currency: str) -> None:
    with _opt_lock:
        old = _opt_cache.pop(currency, None)
    try:
        if not deribit_options(currency, None).get("ok") and old is not None:
            with _opt_lock:  # the source failed: keep answering with the last book
                _opt_cache.setdefault(currency, old)
    finally:
        with _opt_lock:
            _opt_bg.discard(currency)


DISCLAIMER = "Informativno, nije financijski savjet. Pravila su opisna i nisu zasebno backtestirana."
DIR_WORD = {1: "GORE", -1: "DOLJE", 0: "NEUTRALNO"}


# ------------------------------------------------------------------ maths
def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def touch_prob(price: float, level: float, sigma: float, days: float) -> float | None:
    """P(cijena dotakne razinu unutar `days` dana) za slučajni hod bez trenda (princip refleksije)."""
    if price <= 0 or level <= 0 or sigma <= 0 or days <= 0:
        return None
    d = abs(math.log(level / price))
    return float(min(1.0, 2.0 * (1.0 - _phi(d / (sigma * math.sqrt(days))))))


def up_first(price: float, lo: float, hi: float) -> float | None:
    """P(prvo dođe do `hi` prije `lo`) za slučajni hod bez trenda u log-cijeni."""
    if not (0 < lo < price < hi):
        return None
    return float((math.log(price) - math.log(lo)) / (math.log(hi) - math.log(lo)))


def ranges(price: float, sigma: float) -> list[dict]:
    out = []
    for label, days in HORIZONS:
        s = sigma * math.sqrt(days)
        out.append(
            {
                "label": label,
                "days": days,
                "s1_lo": price * math.exp(-s),
                "s1_hi": price * math.exp(s),
                "s2_lo": price * math.exp(-2 * s),
                "s2_hi": price * math.exp(2 * s),
                "move_pct": (math.exp(s) - 1) * 100,
            }
        )
    return out


def binom_p(k: int, n: int, p0: float) -> float:
    """Exact two-sided binomial test (sum of outcomes no more likely than the observed one)."""
    if n <= 0 or not 0 < p0 < 1:
        return 1.0

    def lp(i: int) -> float:
        return (
            math.lgamma(n + 1)
            - math.lgamma(i + 1)
            - math.lgamma(n - i + 1)
            + i * math.log(p0)
            + (n - i) * math.log(1 - p0)
        )

    obs = lp(k)
    return float(min(1.0, sum(math.exp(lp(i)) for i in range(n + 1) if lp(i) <= obs + 1e-9)))


def level_reaction(logp: np.ndarray, window: int = 20, fwd: int = 5) -> dict:
    """Što se povijesno događalo `fwd` dana nakon zatvaranja na 20-dnevnom minimumu / maksimumu.

    Događaji se ne preklapaju (nakon događaja preskače se `fwd` dana), uspoređuje se s osnovnom stopom rasta.
    """
    n = len(logp)
    if n < window + fwd + 30:
        return {"ok": False, "why": "premalo povijesti"}
    fr = logp[fwd:] - logp[:-fwd]  # fr[t] = return from t to t+fwd
    idx = np.arange(window, n - fwd)
    base = float(np.mean(fr[idx] > 0))
    out: dict[str, Any] = {"ok": True, "window": window, "fwd": fwd, "base_up": base, "n_days": int(len(idx))}
    for name, test in (
        ("low", lambda t: logp[t] <= logp[t - window : t].min()),
        ("high", lambda t: logp[t] >= logp[t - window : t].max()),
    ):
        ev: list[int] = []
        nxt = 0
        for t in idx:
            if t >= nxt and test(t):
                ev.append(int(t))
                nxt = int(t) + fwd
        if not ev:
            out[name] = {"n": 0}
            continue
        r = fr[ev]
        k = int(np.sum(r > 0))
        p = binom_p(k, len(ev), base)
        out[name] = {
            "n": len(ev),
            "up": k / len(ev),
            "mean_pct": float((np.exp(np.mean(r)) - 1) * 100),
            "p": p,
            "significant": bool(p < 0.05 and len(ev) >= 30),
        }
    return out


def drift(logp: np.ndarray, days: int) -> dict | None:
    if len(logp) < days + 2:
        return None
    r = np.diff(logp[-(days + 1) :])
    sd = float(np.std(r, ddof=1))
    t = float(np.mean(r) / (sd / math.sqrt(len(r)))) if sd > 0 else 0.0
    return {"days": days, "ret_pct": float((math.exp(float(np.sum(r))) - 1) * 100), "t": t}


# ------------------------------------------------------------------ order flow
def candle_profile(candles: list[CandleDTO], bins: int = 40, area: float = 0.7) -> dict:
    """POC/VAH/VAL iz svijeća: volumen svake svijeće raspoređen jednoliko po njezinom rasponu.

    Bez volumena (FX izvori) računa se profil vremena na cijeni (TPO): svaka svijeća ima jednaku težinu.
    """
    cs = [c for c in candles if c.high >= c.low > 0]
    if len(cs) < 10:
        return {}
    lo, hi = min(c.low for c in cs), max(c.high for c in cs)
    if hi <= lo:
        return {}
    use_vol = sum(c.volume or 0 for c in cs) > 0
    step = (hi - lo) / bins
    w = np.zeros(bins)
    for c in cs:
        a = min(bins - 1, int((c.low - lo) / step))
        b = min(bins - 1, int((c.high - lo) / step))
        w[a : b + 1] += (c.volume if use_vol else 1.0) / (b - a + 1)
    rows = [{"price": lo + (i + 0.5) * step, "bid": w[i] / 2, "ask": w[i] / 2} for i in range(bins)]
    vp = volume_profile([{"rows": rows}], area)
    vp["kind"] = "volumen" if use_vol else "vrijeme na cijeni (TPO, izvor nema volumen)"
    vp["step"] = step
    vp["from"] = cs[0].ts.isoformat()
    vp["bars"] = len(cs)
    return vp


def location(price: float, vp: dict) -> tuple[int, str]:
    if not vp:
        return 0, "nema podataka"
    if price > vp["vah"]:
        return (
            1,
            "Cijena je IZNAD područja vrijednosti (VAH): kupci prihvaćaju više cijene — "
            "dok se drži iznad VAH, bias gore.",
        )
    if price < vp["val"]:
        return (
            -1,
            "Cijena je ISPOD područja vrijednosti (VAL): prodavači prihvaćaju niže cijene — "
            "dok je ispod VAL, bias dolje.",
        )
    return 0, (
        "Cijena je UNUTAR područja vrijednosti (balans): tržište rotira između VAL i VAH. Po AMT kupuje se kod VAL, "
        "prodaje kod VAH, a smjer se potvrđuje tek izlaskom i zadržavanjem izvan."
    )


# ------------------------------------------------------------------ options (Deribit, free public API)
def _parse_opt(name: str) -> tuple[str, float, str] | None:
    parts = name.split("-")
    if len(parts) != 4 or parts[3] not in ("C", "P"):
        return None
    try:
        return parts[1], float(parts[2]), parts[3]
    except ValueError:
        return None


def _expiry(code: str) -> datetime | None:
    try:
        return datetime.strptime(code.title(), "%d%b%y").replace(hour=8, tzinfo=UTC)
    except ValueError:
        return None


def max_pain(calls: dict[float, float], puts: dict[float, float]) -> float | None:
    strikes = sorted(set(calls) | set(puts))
    if not strikes:
        return None
    best, pain = None, math.inf
    for k in strikes:
        v = sum(oi * max(0.0, k - s) for s, oi in calls.items()) + sum(oi * max(0.0, s - k) for s, oi in puts.items())
        if v < pain:
            best, pain = k, v
    return best


def options_summary(rows: list[dict], price: float | None, now: datetime | None = None, days: int = 45) -> dict:
    now = now or datetime.now(UTC)
    calls: dict[float, float] = {}
    puts: dict[float, float] = {}
    by_exp: dict[str, float] = {}
    under = None
    c_all = p_all = 0.0
    for r in rows:
        meta = _parse_opt(str(r.get("instrument_name", "")))
        oi = float(r.get("open_interest") or 0)
        if meta is None or oi <= 0:
            continue
        code, k, side = meta
        exp = _expiry(code)
        if exp is None or exp < now:
            continue
        under = under or r.get("underlying_price")
        if side == "C":
            c_all += oi
        else:
            p_all += oi
        if exp > now + timedelta(days=days):
            continue
        by_exp[code] = by_exp.get(code, 0.0) + oi
        book = calls if side == "C" else puts
        book[k] = book.get(k, 0.0) + oi
    if not calls and not puts:
        return {"ok": False, "why": "nema otvorenih pozicija u opcijama"}
    px = float(price or under or 0)
    main = max(by_exp, key=lambda e: by_exp[e]) if by_exp else None
    mc: dict[float, float] = {}
    mp: dict[float, float] = {}
    if main:
        for r in rows:
            meta = _parse_opt(str(r.get("instrument_name", "")))
            if meta and meta[0] == main and float(r.get("open_interest") or 0) > 0:
                book = mc if meta[2] == "C" else mp
                book[meta[1]] = book.get(meta[1], 0.0) + float(r["open_interest"])
    above = {k: v for k, v in calls.items() if k > px}
    below = {k: v for k, v in puts.items() if k < px}
    call_wall = max(above, key=lambda k: above[k]) if above else None
    put_wall = max(below, key=lambda k: below[k]) if below else None
    pain = max_pain(mc, mp)
    strikes = sorted(set(calls) | set(puts), key=lambda k: -(calls.get(k, 0) + puts.get(k, 0)))[:12]
    return {
        "ok": True,
        "price": px,
        "pcr": (p_all / c_all) if c_all else None,
        "call_oi": c_all,
        "put_oi": p_all,
        "main_expiry": main,
        "main_expiry_oi": by_exp.get(main or "", 0.0),
        "max_pain": pain,
        "call_wall": call_wall,
        "put_wall": put_wall,
        "top_strikes": sorted(
            ({"strike": k, "call": calls.get(k, 0.0), "put": puts.get(k, 0.0)} for k in strikes),
            key=lambda x: x["strike"],
        ),
        "days": days,
    }


def deribit_options(currency: str, price: float | None, client: httpx.Client | None = None) -> dict:
    from app.services.quant import _api_process

    with _opt_lock:
        hit = _opt_cache.get(currency)
        fresh = hit and time.time() - hit[0] < OPT_TTL
        if hit and client is None and (fresh or _api_process()):
            if not fresh and currency not in _opt_bg:  # web request: the stale book now, a new one in the background
                _opt_bg.add(currency)
                threading.Thread(target=_refresh_options, args=(currency,), daemon=True).start()
            rows = hit[1]["rows"]
            return {**options_summary(rows, price), "source": "Deribit (javni API)", "at": hit[1]["at"]}
        failed = _opt_fail.get(currency)
        if client is None and failed and time.time() - failed < OPT_RETRY_S:
            return {
                "ok": False,
                "why": "Izvor opcija (Deribit) trenutno nije dostupan (ponovni pokušaj za par minuta).",
                "source": "Deribit (javni API)",
            }
    try:
        c = client or httpx.Client(timeout=httpx.Timeout(15, connect=8), headers={"User-Agent": "SmartTrade/1.0"})
        r = c.get(DERIBIT, params={"currency": currency, "kind": "option"})
        r.raise_for_status()
        rows = r.json().get("result") or []
    except (httpx.HTTPError, ValueError) as exc:
        if client is None:
            _opt_fail[currency] = time.time()
        return {
            "ok": False,
            "why": "Izvor opcija (Deribit) trenutno nije dostupan.",
            "error": str(exc)[:120],
            "source": "Deribit (javni API)",
        }
    at = datetime.now(UTC).isoformat()
    with _opt_lock:
        _opt_cache[currency] = (time.time(), {"rows": rows, "at": at})
        _opt_fail.pop(currency, None)
    return {**options_summary(rows, price), "source": "Deribit (javni API)", "at": at}


def options_view(symbol: str, price: float | None, fetch: bool = True) -> dict:
    cur = OPT_UNDERLYING.get(symbol)
    if cur is None:
        return {
            "ok": False,
            "available": False,
            "why": "Opcijski podaci (OI, GEX, skew) za ovaj element nisu javno dostupni. "
            "Pokrivenost: BTC i ETH (Deribit).",
            "dir": None,
        }
    o: dict[str, Any] = deribit_options(cur, price) if fetch else {"ok": False, "why": "nije dohvaćeno"}
    o["available"] = True
    if not o.get("ok"):
        o["dir"] = None
        return o
    px, pain = o["price"], o.get("max_pain")
    why: list[str] = []
    d = 0
    if pain:
        gap = (pain / px - 1) * 100
        if abs(gap) >= 1:
            d = 1 if gap > 0 else -1
            why.append(
                f"Max pain za glavni rok ({o['main_expiry']}) je {pain:,.0f} ({gap:+.1f} % od cijene): "
                f"pred istek cijena se često vuče prema toj razini — moguće povlačenje {DIR_WORD[d].lower()}."
            )
        else:
            why.append(f"Cijena je blizu max paina ({pain:,.0f}) — opcije ne vuku jasno ni gore ni dolje.")
    if o.get("call_wall"):
        why.append(f"Call zid {o['call_wall']:,.0f}: najveći open interest u callovima iznad cijene — česti otpor.")
    if o.get("put_wall"):
        why.append(f"Put zid {o['put_wall']:,.0f}: najveći open interest u putovima ispod cijene — česta podrška.")
    if o.get("pcr") is not None:
        pcr = o["pcr"]
        tone = (
            "više zaštite od pada (oprez / moguć kontrarijanski odskok)"
            if pcr > 1
            else "prevladavaju callovi (optimizam)"
        )
        why.append(f"Omjer put/call (OI) {pcr:.2f}: {tone}.")
    o["dir"] = d
    o["why"] = why
    return o


# ------------------------------------------------------------------ macro (why)
def macro_how(asset_class: str, symbol: str) -> list[str]:
    s = symbol.upper()
    if asset_class == "fx" and len(s) == 6:
        if s.endswith("USD"):
            return [
                f"Kako: rast američkih prinosa (Fed jastrebovski, jak CPI/NFP) privlači kapital u USD → {s} pada; "
                f"pad prinosa → slabiji dolar → {s} raste.",
                f"Druga strana para ({s[:3]}) ovisi o svojoj središnjoj banci: "
                f"veća razlika kamata u korist {s[:3]} gura par gore.",
            ]
        if s.startswith("USD"):
            return [f"Kako: rast američkih prinosa → jači USD → {s} raste; pad prinosa → {s} pada."]
        return [
            f"Kako: {s} je križni par — američki prinosi na njega ne djeluju izravno. Presudna je razlika kamata "
            f"{s[:3]} vs {s[3:]} (za to aplikacija nema besplatan dnevni izvor), pa je makro ocjena ovdje prazna."
        ]
    if asset_class == "metal":
        return [
            "Kako: zlato ne nosi kamatu — rast realnih prinosa i jači dolar ga pritišću; "
            "pad prinosa i slabiji dolar ga dižu."
        ]
    if asset_class in ("stock", "etf", "index"):
        return [
            "Kako: viši kratkoročni prinosi znače skuplji novac i nižu sadašnju vrijednost zarade → "
            "pritisak na dionice "
            "(najjače na tehnološke, NQ/US100); pad prinosa pomaže."
        ]
    if asset_class == "crypto":
        return [
            "Kako: kripto se ponaša kao rizična imovina — pada kad prinosi i dolar rastu, "
            "raste kad se uvjeti financiranja olabave."
        ]
    return []


def calendar(db: Session, symbol: str, days: int = 7) -> list[dict]:
    ccys = P.currencies(symbol) or {"USD"}
    now = datetime.now(UTC)
    rows = db.scalars(
        select(NewsItem)
        .where(NewsItem.kind == "CALENDAR", NewsItem.impact == "high")
        .where(NewsItem.published_at >= now, NewsItem.published_at <= now + timedelta(days=days))
        .order_by(NewsItem.published_at)
        .limit(40)
    ).all()
    out = []
    for n in rows:
        if ccys & set(n.symbols or []):
            out.append(
                {
                    "time": n.published_at.isoformat(),
                    "title": n.title,
                    "ccy": sorted(ccys & set(n.symbols or [])),
                    "is_demo": n.is_demo,
                }
            )
    return out[:10]


# ------------------------------------------------------------------ synthesis
def _sign(v: float | None, th: float = 0.25) -> int:
    if v is None or abs(v) < th:
        return 0
    return 1 if v > 0 else -1


def _score_text(v: float | None) -> str:
    return "nema podataka" if v is None else f"ocjena {v:+.2f}"


def verdict(factors: list[dict]) -> int:
    s = sum(f["dir"] for f in factors)
    return 1 if s >= 2 else -1 if s <= -2 else 0


def _far(price: float, level: float, min_log: float) -> bool:
    return abs(math.log(level / price)) >= min_log


def plan(
    direction: int, price: float, levels: list[dict], sigma: float | None, days: int, min_log: float | None = None
) -> dict | None:
    """Cilj = najbliža razina u smjeru unutar 1σ raspona; poništenje = najbliža razina na drugoj strani.

    Razine bliže od pola dnevne volatilnosti preskaču se (to je šum, ne cilj).
    """
    if not direction or not sigma or price <= 0:
        return None
    band = sigma * math.sqrt(days)
    md = min_log if min_log is not None else 0.5 * sigma
    up_lim, dn_lim = price * math.exp(band), price * math.exp(-band)
    above = sorted(lv["price"] for lv in levels if price < lv["price"] <= up_lim and _far(price, lv["price"], md))
    below = sorted(
        (lv["price"] for lv in levels if dn_lim <= lv["price"] < price and _far(price, lv["price"], md)), reverse=True
    )
    if direction > 0:
        target = above[0] if above else up_lim
        stop = below[0] if below else dn_lim
        p = up_first(price, stop, target)
    else:
        target = below[0] if below else dn_lim
        stop = above[0] if above else up_lim
        p_up = up_first(price, target, stop)
        p = None if p_up is None else 1 - p_up
    return {"target": target, "invalidation": stop, "p_target_first": p, "days": days}


def deep(db: Session, user: User, symbol: str, fetch: bool = True) -> dict:
    inst = db.get(Instrument, symbol.upper())
    if inst is None:
        raise KeyError(symbol)
    sym = inst.symbol
    macro = N.macro_inputs(fetch=False)
    a = N.assess(db, user, inst, macro)
    _, mwhy = N.macro_score(inst.asset_class, sym, macro)
    from app.services import cot as COT

    _, cwhy = COT.for_symbol(sym)
    d_res = get_series(db, sym, "1d", 400)
    h4_res = get_series(db, sym, "4h", 300)
    h1_res = get_series(db, sym, "1h", 300)
    # DEMO candles would give made-up levels: they are left out (indices then use FRED daily closes below)
    daily = d_res.candles if d_res.status == "ok" and not d_res.is_demo else []
    h4 = h4_res.candles if h4_res.status == "ok" and not h4_res.is_demo else []
    h1 = h1_res.candles if h1_res.status == "ok" and not h1_res.is_demo else []
    no_price = d_res.is_demo and not QS.index_close(sym)
    demo = bool(a["is_demo"] or (no_price and (d_res.is_demo or h1_res.is_demo)))
    # freshest close of the same source the levels come from (daily candles can lag the hourly ones)
    last = max((x[-1] for x in (daily, h4, h1) if x), key=lambda c: c.ts, default=None)
    price = last.close if last else a.get("price")
    ref_day = last.ts.date() if last else None
    prior = [c for c in daily if ref_day is None or c.ts.date() < ref_day]  # completed days only

    # --- statistics on real daily closes where possible
    lp: dict[str, Any] = QS.daily_log_prices(db, sym) if fetch else {"error": "nije dohvaćeno"}
    if "series" in lp and len(lp["series"]) > 70:
        logp: np.ndarray = np.asarray(lp["series"].dropna().values, dtype=np.float64)
        stat_src, stat_demo = lp["source"], bool(lp["demo"])
    elif len(daily) > 70:
        logp = np.log(np.array([c.close for c in daily if c.close > 0], dtype=np.float64))
        stat_src, stat_demo = d_res.source, False
    else:
        logp, stat_src, stat_demo = np.array([], dtype=np.float64), lp.get("error", "nema podataka"), False
    demo = demo or stat_demo
    sigma = float(np.std(np.diff(logp[-61:]), ddof=1)) if len(logp) > 61 else None
    sigma_y = float(np.std(np.diff(logp[-251:]), ddof=1)) if len(logp) > 251 else None
    closes = np.array([c.close for c in prior if c.close > 0], dtype=np.float64)
    if len(closes) < 21:  # no candles: fall back to the statistics series for price levels
        closes = np.exp(logp)
    sma200 = float(np.mean(closes[-200:])) if len(closes) >= 200 else None
    d20, d250 = drift(logp, 20), drift(logp, 250)
    if price is None and len(logp):
        price = float(math.exp(logp[-1]))

    # --- levels
    levels: list[dict] = []

    def add(name: str, v: float | None, src: str) -> None:
        if v and v > 0:
            levels.append({"name": name, "price": float(v), "src": src})

    if prior:
        add("PDH", prior[-1].high, "dnevne svijeće")
        add("PDL", prior[-1].low, "dnevne svijeće")
        wk = [w for w in AN.weekly(prior) if ref_day is None or w.ts.isocalendar()[:2] != ref_day.isocalendar()[:2]]
        if wk:
            add("PWH", wk[-1].high, "dnevne svijeće")
            add("PWL", wk[-1].low, "dnevne svijeće")
    if len(closes) >= 20:
        add("20D max", float(closes[-20:].max()), "zatvaranja")
        add("20D min", float(closes[-20:].min()), "zatvaranja")
    add("SMA 200D", sma200, "zatvaranja")
    vp_s = candle_profile(h1[-120:])
    vp_l = candle_profile(daily[-60:])
    for tag, vp in (("5D", vp_s), ("60D", vp_l)):
        if vp:
            add(f"POC {tag}", vp["poc"], vp["kind"])
            add(f"VAH {tag}", vp["vah"], vp["kind"])
            add(f"VAL {tag}", vp["val"], vp["kind"])
    opt = options_view(sym, price, fetch=fetch)
    if opt.get("ok"):
        add("Max pain", opt.get("max_pain"), "Deribit")
        add("Call zid", opt.get("call_wall"), "Deribit")
        add("Put zid", opt.get("put_wall"), "Deribit")
    if price:
        for lv in levels:
            lv["dist_pct"] = (lv["price"] / price - 1) * 100
            lv["side"] = "iznad" if lv["price"] > price else "ispod"
            lv["touch_5d"] = touch_prob(price, lv["price"], sigma, 5) if sigma else None
            lv["touch_21d"] = touch_prob(price, lv["price"], sigma, 21) if sigma else None
        levels.sort(key=lambda x: -x["price"])

    # --- up-or-down-first between nearest support and resistance
    updown = None
    if price and levels:
        md = 0.5 * (sigma or 0.0)  # skip levels closer than half a day's move: noise, not a decision point
        ab = [lv for lv in levels if lv["price"] > price and _far(price, lv["price"], md)]
        be = [lv for lv in levels if lv["price"] < price and _far(price, lv["price"], md)]
        if sigma:  # no level far enough: use the 1-week 1σ band as the boundary
            band = sigma * math.sqrt(5)
            ab = ab or [
                {"name": "+1σ (1 tj.)", "price": price * math.exp(band), "dist_pct": (math.exp(band) - 1) * 100}
            ]
            be = be or [
                {"name": "−1σ (1 tj.)", "price": price * math.exp(-band), "dist_pct": (math.exp(-band) - 1) * 100}
            ]
        if ab and be:
            hi, lo = ab[-1], be[0]
            pu = up_first(price, lo["price"], hi["price"])
            updown = {"up": hi, "down": lo, "p_up_first": pu}

    # --- pillars
    m_comp = a["components"].get("macro")
    m_dir = _sign(m_comp) if m_comp is not None else None
    of_dir, of_text = location(price or 0, vp_s)
    of_dir_l, of_text_l = location(price or 0, vp_l)
    pillars = {
        "macro": {
            "dir": m_dir,
            "score": m_comp,
            "why": mwhy,
            "how": macro_how(inst.asset_class, sym),
            "cot": cwhy,
            "news_score": a["components"].get("news"),
            "calendar": calendar(db, sym),
            "status": a.get("macro_status"),
        },
        "options": opt,
        "orderflow": {
            "dir": of_dir if vp_s else None,
            "text": of_text,
            "profile_5d": {k: vp_s.get(k) for k in ("poc", "vah", "val", "kind", "bars")} if vp_s else None,
            "profile_60d": {k: vp_l.get(k) for k in ("poc", "vah", "val", "kind", "bars")} if vp_l else None,
            "text_60d": of_text_l,
            "dir_60d": of_dir_l if vp_l else None,
            "footprint": sym.endswith("USDT"),
        },
    }
    dirs = [pillars["macro"]["dir"], opt.get("dir"), pillars["orderflow"]["dir"]]
    avail = [d for d in dirs if d is not None]
    same = [d for d in avail if d != 0]
    n_agree = max((same.count(1), same.count(-1)), default=0)
    if len(avail) == 3 and avail[0] != 0 and len(set(avail)) == 1:
        agree = {"all": True, "dir": avail[0], "n": 3, "text": f"Usklađenost 3/3 · {DIR_WORD[avail[0]]}"}
    else:
        agree = {"all": False, "dir": 0, "n": n_agree, "text": f"Usklađenost {n_agree}/3"}

    b_d, b_h4 = AN.tf_bias(daily), AN.tf_bias(h4)
    b_w = AN.tf_bias(AN.weekly(daily))
    short: list[dict] = [
        {
            "name": "Dnevni bias (D)",
            "dir": b_d["dir"] if b_d else 0,
            "text": "prema likvidnosti prethodnog dana" if b_d else "nema podataka",
        },
        {
            "name": "H4 bias",
            "dir": b_h4["dir"] if b_h4 else 0,
            "text": "prema likvidnosti prethodne H4 svijeće" if b_h4 else "nema podataka",
        },
        {
            "name": "Order flow (5D profil)",
            "dir": of_dir if vp_s else 0,
            "text": "položaj prema VAH/VAL" if vp_s else "nema podataka",
        },
        {
            "name": "Vijesti (ton)",
            "dir": _sign(a["components"].get("news")),
            "text": _score_text(a["components"].get("news")),
        },
        {
            "name": "Moment 20D",
            "dir": (1 if d20["t"] > 1 else -1 if d20["t"] < -1 else 0) if d20 else 0,
            "text": f"{d20['ret_pct']:+.2f} %, t={d20['t']:.1f}" if d20 else "nema podataka",
        },
    ]
    long: list[dict] = [
        {
            "name": "Makro (FRED)",
            "dir": m_dir or 0,
            "text": _score_text(m_comp),
        },
        {
            "name": "COT (veliki igrači)",
            "dir": _sign(a["components"].get("cot")),
            "text": cwhy[0] if cwhy else "nema podataka",
        },
        {
            "name": "Cijena vs SMA 200D",
            "dir": (1 if price and sma200 and price > sma200 else -1 if price and sma200 else 0),
            "text": f"SMA200 {sma200:.5g}" if sma200 else "nema podataka",
        },
        {
            "name": "Tjedni bias (W)",
            "dir": b_w["dir"] if b_w else 0,
            "text": "prema likvidnosti prošlog tjedna" if b_w else "nema podataka",
        },
        {
            "name": "Moment 250D",
            "dir": (1 if d250["t"] > 1 else -1 if d250["t"] < -1 else 0) if d250 else 0,
            "text": f"{d250['ret_pct']:+.1f} %, t={d250['t']:.1f}" if d250 else "nema podataka",
        },
        {
            "name": "Order flow (60D profil)",
            "dir": of_dir_l if vp_l else 0,
            "text": "položaj prema VAH/VAL 60 dana" if vp_l else "nema podataka",
        },
    ]
    s_dir, l_dir = verdict(short), verdict(long)
    synth = {
        "short": {
            "dir": s_dir,
            "word": DIR_WORD[s_dir],
            "horizon": "dani do tjedan",
            "factors": short,
            "plan": plan(s_dir, price or 0, levels, sigma, 5),
        },
        "long": {
            "dir": l_dir,
            "word": DIR_WORD[l_dir],
            "horizon": "mjeseci",
            "factors": long,
            "plan": plan(l_dir, price or 0, levels, sigma_y or sigma, 63, (sigma or 0) * math.sqrt(5)),
        },
    }

    return {
        "symbol": sym,
        "name": inst.name,
        "asset_class": inst.asset_class,
        "price": price,
        "is_demo": demo,
        "generated_at": datetime.now(UTC).isoformat(),
        "pillars": pillars,
        "agreement": agree,
        "stats": {
            "source": stat_src,
            "demo": stat_demo,
            "n": int(len(logp)),
            "sigma_d_pct": sigma * 100 if sigma else None,
            "sigma_y_pct": sigma_y * math.sqrt(252) * 100 if sigma_y else None,
            "atr_d": AN.atr(daily),
            "ranges": ranges(price, sigma) if price and sigma else [],
            "drift_20": d20,
            "drift_250": d250,
            "reaction": level_reaction(logp) if len(logp) else {"ok": False, "why": "nema podataka"},
            "updown": updown,
        },
        "levels": levels,
        "synthesis": synth,
        "validated": False,
        "note": DISCLAIMER + " Vjerojatnosti pretpostavljaju slučajni hod bez trenda s volatilnošću zadnjih 60 dana"
        " — to je model, ne prognoza.",
    }
