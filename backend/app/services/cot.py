"""Commitments of Traders (CFTC, Legacy futures-only report) — free public data, no key.

Speculative (non-commercial) net position as % of open interest, compared with its own last year:
score = (current − 52-week mean) / 52-week std, clipped to −2..+2 (positive = speculators unusually long).
The sign is flipped where the futures contract is the quote side (USD/JPY uses the yen contract).
Weekly data (Tuesday positions, published Friday). Cached for 24 h; the worker refreshes it.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import numpy as np

from app.core import state
from app.services.providers.base import ProviderUnavailable

URL = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
CONTRACTS = {  # cftc_contract_market_code → label
    "099741": "EURO FX",
    "096742": "BRITISH POUND",
    "097741": "JAPANESE YEN",
    "088691": "GOLD",
    "084691": "SILVER",
    "13874A": "E-MINI S&P 500",
    "209742": "NASDAQ MINI",
    "124603": "DJIA x$5",
    "133741": "BITCOIN",
    "146021": "ETHER",
}
# instrument → (contract code, sign)
MAP = {
    "EURUSD": ("099741", 1),
    "GBPUSD": ("096742", 1),
    "USDJPY": ("097741", -1),
    "XAUUSD": ("088691", 1),
    "GLD": ("088691", 1),
    "XAGUSD": ("084691", 1),
    "SLV": ("084691", 1),
    "US500": ("13874A", 1),
    "SPY": ("13874A", 1),
    "VOO": ("13874A", 1),
    "US100": ("209742", 1),
    "QQQ": ("209742", 1),
    "US30": ("124603", 1),
    "BTCUSDT": ("133741", 1),
    "ETHUSDT": ("146021", 1),
}


def score_series(rows: list[dict]) -> dict | None:
    """rows newest first: dicts with noncomm long/short and open interest."""
    vals = []
    for r in rows:
        try:
            oi = float(r["open_interest_all"])
            net = float(r["noncomm_positions_long_all"]) - float(r["noncomm_positions_short_all"])
        except (KeyError, TypeError, ValueError):
            continue
        if oi > 0:
            vals.append((r.get("report_date_as_yyyy_mm_dd", "")[:10], net / oi))
    if len(vals) < 10:
        return None
    cur = vals[0][1]
    hist = np.array([v for _, v in vals[:52]])
    sd = float(hist.std(ddof=1))
    z = 0.0 if sd == 0 else (cur - float(hist.mean())) / sd
    chg4 = cur - vals[4][1] if len(vals) > 4 else None
    return {"date": vals[0][0], "net_pct": cur, "change_4w": chg4, "z": float(np.clip(z, -2, 2))}


def fetch(code: str, client: httpx.Client | None = None) -> list[dict]:
    c = client or httpx.Client(timeout=20, headers={"User-Agent": "SmartTrade/1.0"})
    try:
        r = c.get(
            URL,
            params={
                "$where": f"cftc_contract_market_code='{code}'",
                "$order": "report_date_as_yyyy_mm_dd DESC",
                "$limit": 60,
            },
        )
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderUnavailable(f"cftc: {exc}") from exc


def refresh(client: httpx.Client | None = None) -> dict:
    out: dict = {"at": datetime.now(UTC).isoformat(), "contracts": {}, "error": None}
    for code in CONTRACTS:
        try:
            s = score_series(fetch(code, client))
            if s:
                out["contracts"][code] = s
        except ProviderUnavailable as exc:
            out["error"] = str(exc)[:160]
            break
    state.put("cot", out)
    return out


def latest(fetch_if_stale: bool = False) -> dict:
    d = state.get("cot")
    fresh = d and datetime.fromisoformat(d["at"]) > datetime.now(UTC) - timedelta(hours=24)
    if not fresh and fetch_if_stale:
        return refresh()
    return d or {"contracts": {}, "error": "COT još nije pročitan (radnik osvježava dnevno)"}


def for_symbol(symbol: str, data: dict | None = None) -> tuple[float | None, list[str]]:
    m = MAP.get(symbol.upper())
    if not m:
        return None, []
    d = data if data is not None else latest()
    s = (d.get("contracts") or {}).get(m[0])
    if not s:
        return None, []
    sc = float(np.clip(s["z"] * m[1], -2, 2))
    why = [
        f"COT {CONTRACTS[m[0]]} ({s['date']}): špekulanti neto {s['net_pct'] * 100:+.1f} % OI, "
        f"{s['z']:+.1f} σ prema prošloj godini"
    ]
    return sc, why
