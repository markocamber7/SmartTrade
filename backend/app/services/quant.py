"""Kvantitativne financije in the app: Isplativost parova (any two instruments), holding profile for investments,
live footprint / order flow from Binance trades, and the lab report (lab/output/quant_report.json).

Data sources (all free, no key):
- FX: FRED daily rates (H.10), any cross is built from the USD legs (e.g. EURCHF = EURUSD / USDCHF);
- crypto (*USDT): Binance public daily klines and aggTrades (data-api.binance.vision);
- stocks / ETFs / indices in the catalog: the app's own market-data provider (DEMO is labelled).
Everything is "Informativno, nije financijski savjet"; estimates are historical, never a promise.
"""

from __future__ import annotations

import json
import math
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from engine import orderflow as OF
from engine import pairs as PR

LAB_OUT = Path(__file__).resolve().parents[2] / "lab" / "output"
BINANCE = "https://data-api.binance.vision"
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
DISCLAIMER = "Informativno, nije financijski savjet. Procjene su iz povijesnih podataka, nisu obećanje dobiti."

# currency -> (FRED series, True if the series is USD per 1 unit of the currency)
FX_LEGS: dict[str, tuple[str, bool]] = {
    "EUR": ("DEXUSEU", True),
    "GBP": ("DEXUSUK", True),
    "AUD": ("DEXUSAL", True),
    "NZD": ("DEXUSNZ", True),
    "CHF": ("DEXSZUS", False),
    "JPY": ("DEXJPUS", False),
    "CAD": ("DEXCAUS", False),
    "NOK": ("DEXNOUS", False),
    "SEK": ("DEXSDUS", False),
    "DKK": ("DEXDNUS", False),
    "CNY": ("DEXCHUS", False),
    "MXN": ("DEXMXUS", False),
    "INR": ("DEXINUS", False),
    "KRW": ("DEXKOUS", False),
    "BRL": ("DEXBZUS", False),
    "ZAR": ("DEXSFUS", False),
    "SGD": ("DEXSIUS", False),
    "HKD": ("DEXHKUS", False),
}
COSTS = {"fx": 0.0002, "crypto": 0.0018, "stock": 0.001, "etf": 0.001, "index": 0.0005, "commodity": 0.001}

_cache: dict[str, tuple[float, object]] = {}
_lock = threading.Lock()
TTL = 6 * 3600


def _cached(key: str, fn, ttl: int = TTL):  # noqa: ANN001, ANN202
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _lock:
        _cache[key] = (time.time(), val)
    return val


def _client() -> httpx.Client:
    return httpx.Client(timeout=30, follow_redirects=True)


def _fred(sid: str) -> pd.Series:
    def load() -> pd.Series:
        with _client() as c:
            r = c.get(FRED_CSV, params={"id": sid})
            r.raise_for_status()
        rows = [ln.split(",") for ln in r.text.splitlines()[1:]]
        s = pd.Series({pd.Timestamp(d): float(v) for d, v in rows if v not in (".", "")}).sort_index()
        return s[s > 0]

    return _cached(f"fred:{sid}", load)


def _usd_value(ccy: str) -> pd.Series | None:
    """log(USD per 1 unit of ccy); USD itself is 0."""
    if ccy not in FX_LEGS:
        return None
    sid, usd_per = FX_LEGS[ccy]
    s = np.log(_fred(sid))
    return s if usd_per else -s


def fx_series(symbol: str) -> pd.Series | None:
    sym = symbol.upper().replace("/", "")
    if len(sym) != 6:
        return None
    a, b = sym[:3], sym[3:]
    if a == b or {a, b} - (set(FX_LEGS) | {"USD"}):
        return None
    la = _usd_value(a) if a != "USD" else None
    lb = _usd_value(b) if b != "USD" else None
    if la is None and lb is None:
        return None
    if la is None:
        return -lb  # type: ignore[operator]
    if lb is None:
        return la
    j = pd.concat([la, lb], axis=1, join="inner").dropna()
    return j.iloc[:, 0] - j.iloc[:, 1]


def crypto_series(symbol: str, limit: int = 1000) -> pd.Series | None:
    def load() -> pd.Series | None:
        with _client() as c:
            r = c.get(f"{BINANCE}/api/v3/klines", params={"symbol": symbol, "interval": "1d", "limit": limit})
            if r.status_code == 400:
                return None
            r.raise_for_status()
        rows = r.json()
        s = pd.Series({pd.Timestamp(int(k[0]), unit="ms"): float(k[4]) for k in rows})
        return np.log(s[s > 0])

    return _cached(f"bn:{symbol}", load)


def daily_log_prices(db: Session, symbol: str) -> dict:
    """{"series": pd.Series of log closes, "source": str, "asset_class": str, "demo": bool} or {"error": str}."""
    from app.models import Instrument
    from app.services.market import get_series

    sym = symbol.upper().strip().replace("/", "")
    try:
        if sym.endswith("USDT") or sym.endswith("USDC"):
            s = crypto_series(sym)
            if s is not None and len(s):
                return {"series": s, "source": "Binance (dnevne svijeće)", "asset_class": "crypto", "demo": False}
        fx = fx_series(sym)
        if fx is not None and len(fx):
            return {"series": fx, "source": "FRED H.10 dnevni tečajevi", "asset_class": "fx", "demo": False}
    except httpx.HTTPError as exc:
        return {"error": f"izvor podataka nedostupan: {str(exc)[:120]}"}
    inst = db.get(Instrument, sym)
    if inst is None:
        return {"error": f"{sym}: nepoznat instrument (FX parovi, *USDT kripto ili instrument iz kataloga)"}
    res = get_series(db, sym, "1d", limit=1000)
    if not res.candles:
        return {"error": f"{sym}: nema podataka ({res.message or res.status})"}
    s = pd.Series(
        {
            pd.Timestamp(c.ts).tz_localize(None) if pd.Timestamp(c.ts).tzinfo else pd.Timestamp(c.ts): c.close
            for c in res.candles
            if c.close and c.close > 0
        }
    ).sort_index()
    return {
        "series": np.log(s),
        "source": res.source + (" (DEMO)" if res.is_demo else ""),
        "asset_class": inst.asset_class,
        "demo": res.is_demo,
    }


def _norm_index(s: pd.Series) -> pd.Series:
    idx = pd.DatetimeIndex(s.index)
    if idx.tz is not None:
        idx = idx.tz_convert(None)
    out = pd.Series(s.to_numpy(), index=idx.normalize())
    return out[~out.index.duplicated(keep="last")]


def pair_report(db: Session, a: str, b: str) -> dict:
    da, dbb = daily_log_prices(db, a), daily_log_prices(db, b)
    for d, s in ((da, a), (dbb, b)):
        if "error" in d:
            return {"ok": False, "error": d["error"], "symbol": s}
    ya, xb = _norm_index(da["series"]), _norm_index(dbb["series"])
    j = pd.concat([ya, xb], axis=1, join="inner").dropna()
    ca, cb = COSTS.get(da["asset_class"], 0.001), COSTS.get(dbb["asset_class"], 0.001)
    r = PR.analyse(j.iloc[:, 0].to_numpy(), j.iloc[:, 1].to_numpy(), ca, cb)
    r.update(
        {
            "a": a.upper(),
            "b": b.upper(),
            "sources": [da["source"], dbb["source"]],
            "demo": bool(da["demo"] or dbb["demo"]),
            "costs_pct": [ca * 100, cb * 100],
            "period": [str(j.index[0].date()), str(j.index[-1].date())] if len(j) else None,
            "disclaimer": DISCLAIMER,
        }
    )
    if r.get("ok"):
        tail = j.iloc[-250:]
        r["chart"] = {
            "dates": [str(d.date()) for d in tail.index],
            "a": [round(float(v), 5) for v in (tail.iloc[:, 0] - tail.iloc[0, 0]) * 100],
            "b": [round(float(v), 5) for v in (tail.iloc[:, 1] - tail.iloc[0, 1]) * 100],
        }
        r["explain"] = explain_pair(r)
    return r


def explain_pair(r: dict) -> list[str]:
    t = r["tests"]
    hl = t["half_life"]["train_days"]
    lines = [
        f"Korelacija dnevnih povrata {t['correlation']['returns']:+.2f} (cijena {t['correlation']['levels']:+.2f}). "
        "Visoka korelacija sama ne znači da se par isplati: cijene mogu ići zajedno i ne vraćati se jedna drugoj.",
        f"Kointegracija (Engle-Granger): statistika {t['cointegration']['stat']} → p {t['cointegration']['p']} "
        f"(kritično 5 %: {PR.EG_CV['5%']}). Hedge omjer β = {t['cointegration']['hedge_ratio']}: "
        f"za 1 jedinicu {r['a']} suprotno {abs(t['cointegration']['hedge_ratio']):.2f} jedinica {r['b']}.",
        (
            "Poluvrijeme: spread nema povrat na sredinu."
            if hl is None
            else f"Poluvrijeme {hl:.0f} dana: odstupanje se u prosjeku prepolovi za toliko dana "
            "(okvirna procjena držanja)."
        ),
        f"ADF na spreadu: {t['adf']['stat']} uz {t['adf']['lags']} lagova (kritično 5 %: {PR.ADF_CV['5%']}).",
    ]
    o = r["oos"]
    if o["n"]:
        lines.append(
            "Test izvan uzorka (zadnjih 30 %, parametri samo iz prvih 70 %): "
            f"{o['n']} tradeova, ukupno {o['total_pct']:+.1f} %, "
            f"Ø {o['mean_pct']:+.2f} % po tradeu nakon troškova, prosječno držanje {o['hold_days']} dana."
        )
    else:
        lines.append("Izvan uzorka nije bilo nijednog signala |z| ≥ 2.")
    return lines


def holding(db: Session, symbol: str) -> dict:
    d = daily_log_prices(db, symbol)
    if "error" in d:
        return {"ok": False, "error": d["error"]}
    s = _norm_index(d["series"])
    prof = PR.holding_profile(s.to_numpy())
    prof.update(
        {
            "ok": True,
            "symbol": symbol.upper(),
            "source": d["source"],
            "demo": d["demo"],
            "from": str(s.index[0].date()),
            "to": str(s.index[-1].date()),
            "disclaimer": DISCLAIMER,
        }
    )
    return prof


# ------------------------------------------------------------------ one element
COST_BY_CLASS = {"crypto": 0.0018, "fx": 0.0002, "forex": 0.0002, "metal": 0.0006, "index": 0.0005}


def symbol_report(db: Session, symbol: str) -> dict:
    """Everything quantitative about ONE element from its daily closes: returns, volatility, drawdown, trend or
    mean reversion (variance ratio), today's z-score, momentum signal, and two simple out-of-sample rule tests."""
    from engine import quant as Q

    d = daily_log_prices(db, symbol)
    if "error" in d:
        return {"ok": False, "error": d["error"]}
    s = _norm_index(d["series"]).dropna()
    lp = s.to_numpy()
    if len(lp) < 120:
        return {"ok": False, "error": f"{symbol.upper()}: premalo dnevnih podataka ({len(lp)})"}
    r = np.diff(lp)
    cost = COST_BY_CLASS.get(d["asset_class"], 0.001)
    year = 365 if d["asset_class"] == "crypto" else 252

    def ret(days: int) -> float | None:
        return float(np.exp(lp[-1] - lp[-1 - days]) - 1) if len(lp) > days else None

    peak = np.maximum.accumulate(lp)
    dd = np.exp(lp - peak) - 1
    w = lp[-20:]
    z_now = float((lp[-1] - w.mean()) / w.std(ddof=1)) if w.std(ddof=1) > 0 else 0.0
    vr = [Q.variance_ratio(lp, q) for q in (2, 5, 10)]
    sig = [v for v in vr if v.get("vr") is not None and abs(v.get("z", 0)) > 1.96]
    if not sig:
        character = "nasumično hodanje: ni trend ni povrat na sredinu nisu statistički značajni"
    elif all(v["vr"] > 1 for v in sig):
        character = "sklono trendu (VR > 1, značajno): pomaci se nastavljaju"
    elif all(v["vr"] < 1 for v in sig):
        character = "sklono povratu na sredinu (VR < 1, značajno): pomaci se djelomično vraćaju"
    else:
        character = "mješovito: ovisi o horizontu"
    mom_now = None
    if len(lp) > 253:
        mom_now = float(np.exp(lp[-22] - lp[-253]) - 1)
    hold = PR.holding_profile(lp)
    return {
        "ok": True,
        "symbol": symbol.upper(),
        "asset_class": d["asset_class"],
        "source": d["source"],
        "demo": d["demo"],
        "from": str(s.index[0].date()),
        "to": str(s.index[-1].date()),
        "days": len(lp),
        "returns": {"1m": ret(21), "3m": ret(63), "1y": ret(year)},
        "vol_annual": float(r.std(ddof=1) * np.sqrt(year)),
        "vol_recent": float(r[-60:].std(ddof=1) * np.sqrt(year)),
        "max_drawdown": float(dd.min()),
        "drawdown_now": float(dd[-1]),
        "z20_now": round(z_now, 2),
        "variance_ratio": vr,
        "character": character,
        "autocorr": Q.autocorr(r, 5),
        "momentum_12_1": mom_now,
        "momentum_signal": None if mom_now is None else ("gore" if mom_now > 0 else "dolje"),
        "mean_reversion": Q.mean_reversion_backtest(lp, cost),
        "ts_momentum": Q.ts_momentum(lp, cost),
        "holding": hold,
        "cost_pct": cost * 100,
        "orderflow": d["asset_class"] == "crypto",
        "disclaimer": DISCLAIMER,
    }


# ------------------------------------------------------------------ footprint
def agg_trades(symbol: str, minutes: int = 60, max_requests: int = 25) -> list[dict]:
    """Public Binance aggTrades for the last `minutes` (paged by fromId, polite request cap)."""
    end = datetime.now(UTC)
    start = end - timedelta(minutes=minutes)
    out: list[dict] = []
    with _client() as c:
        r = c.get(
            f"{BINANCE}/api/v3/aggTrades",
            params={
                "symbol": symbol,
                "startTime": int(start.timestamp() * 1000),
                "endTime": int(start.timestamp() * 1000) + 60_000,
                "limit": 1000,
            },
        )
        r.raise_for_status()
        rows = r.json()
        if not rows:
            return []
        out.extend(rows)
        for _ in range(max_requests - 1):
            r = c.get(
                f"{BINANCE}/api/v3/aggTrades", params={"symbol": symbol, "fromId": out[-1]["a"] + 1, "limit": 1000}
            )
            r.raise_for_status()
            rows = r.json()
            if not rows:
                break
            out.extend(rows)
            if rows[-1]["T"] >= end.timestamp() * 1000:
                break
    return out


def footprint(symbol: str, minutes: int = 60, bar_minutes: int = 5) -> dict:
    sym = symbol.upper()
    if not sym.endswith("USDT"):
        return {
            "ok": False,
            "error": "Footprint traži podatke o svakom tradeu (kupac/prodavač). Imamo ih samo za kriptu "
            "(Binance). FX nema centralnu burzu ni volumen u našim izvorima → nema podataka.",
        }
    try:
        trades = _cached(f"agg:{sym}:{minutes}", lambda: agg_trades(sym, minutes), ttl=60)
    except httpx.HTTPError as exc:
        return {"ok": False, "error": f"Binance nedostupan: {str(exc)[:120]}"}
    fp = OF.footprint(trades, bar_seconds=bar_minutes * 60)
    covered = (trades[-1]["T"] - trades[0]["T"]) / 60000 if trades else 0
    return {
        "ok": True,
        "symbol": sym,
        "trades": len(trades),
        "minutes_covered": round(covered, 1),
        "bar_minutes": bar_minutes,
        **fp,
        "disclaimer": DISCLAIMER,
    }


def lab_report() -> dict:
    p = LAB_OUT / "quant_report.json"
    if not p.exists():
        return {"ok": False, "error": "Lab još nije pokrenut (python -m lab.quant)"}
    return {"ok": True, **json.loads(p.read_text())}


# ------------------------------------------------------------------ order book walls (round 37: ccxt/flowsurface idea)
def group_walls(
    levels: list[list[str]], price: float, bin_pct: float = 0.1, span_pct: float = 3.0, top: int = 5
) -> list:
    """Order book levels grouped into `bin_pct` % price buckets within ±`span_pct` %; the `top` largest buckets."""
    step = price * bin_pct / 100
    buckets: dict[float, float] = {}
    for p_s, q_s in levels:
        p, q = float(p_s), float(q_s)
        if abs(p / price - 1) * 100 > span_pct:
            continue
        b = round(math.floor(p / step) * step, 8)
        buckets[b] = buckets.get(b, 0.0) + q
    rows = sorted(buckets.items(), key=lambda kv: -kv[1])[:top]
    return [
        {"price": b + step / 2, "qty": q, "usd": q * (b + step / 2), "dist_pct": ((b + step / 2) / price - 1) * 100}
        for b, q in rows
    ]


def walls(symbol: str) -> dict:
    """Biggest resting bid/ask clusters from Binance's public order book (snapshot, read-only, no history)."""
    try:
        with _client() as c:
            r = c.get(f"{BINANCE}/api/v3/depth", params={"symbol": symbol, "limit": 5000})
            r.raise_for_status()
            d = r.json()
    except httpx.HTTPError as exc:
        return {"ok": False, "symbol": symbol, "message": f"nema podataka: {exc}"[:160]}
    bids, asks = d.get("bids", []), d.get("asks", [])
    if not bids or not asks:
        return {"ok": False, "symbol": symbol, "message": "nema podataka: prazna knjiga naloga"}
    mid = (float(bids[0][0]) + float(asks[0][0])) / 2
    return {
        "ok": True,
        "symbol": symbol,
        "mid": mid,
        "time": datetime.now(UTC).isoformat(),
        "bids": group_walls(bids, mid),
        "asks": group_walls(asks, mid),
        "bid_total": sum(float(q) for p, q in bids if float(p) >= mid * 0.97),
        "ask_total": sum(float(q) for p, q in asks if float(p) <= mid * 1.03),
        "source": "Binance spot knjiga naloga (javno, 5000 razina)",
        "note": "Zidovi se mogu povući u sekundi (spoofing). Povijest knjige nije besplatno dostupna, pa ovo nije "
        "testirano kao signal (krug 37) — samo prikaz.",
        "disclaimer": DISCLAIMER,
    }
