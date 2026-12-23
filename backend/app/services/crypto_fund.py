"""Crypto "fundamentals" from CoinGecko's public markets endpoint (free; optional COINGECKO_API_KEY demo key).

Crypto has no earnings, so the score uses what is measurable: size (market-cap rank), liquidity (24 h volume /
market cap) and dilution risk (circulating / total supply: future unlocks). Score −2..+2. Cached 24 h.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from app.core import state
from app.core.config import get_settings

URL = "https://api.coingecko.com/api/v3/coins/markets"
IDS = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "BNB": "binancecoin",
    "SOL": "solana",
    "XRP": "ripple",
    "ADA": "cardano",
    "DOGE": "dogecoin",
    "TRX": "tron",
    "LINK": "chainlink",
    "AVAX": "avalanche-2",
    "DOT": "polkadot",
    "LTC": "litecoin",
    "BCH": "bitcoin-cash",
    "XLM": "stellar",
    "ATOM": "cosmos",
    "ETC": "ethereum-classic",
    "FIL": "filecoin",
    "NEAR": "near",
    "UNI": "uniswap",
    "AAVE": "aave",
    "ICP": "internet-computer",
    "HBAR": "hedera-hashgraph",
    "ALGO": "algorand",
    "VET": "vechain",
    "EGLD": "elrond-erd-2",
    "THETA": "theta-token",
    "XTZ": "tezos",
    "NEO": "neo",
    "IOTA": "iota",
    "ZEC": "zcash",
    "DASH": "dash",
    "KAVA": "kava",
    "RUNE": "thorchain",
    "LDO": "lido-dao",
    "IMX": "immutable-x",
    "GRT": "the-graph",
    "SAND": "the-sandbox",
    "MANA": "decentraland",
    "AXS": "axie-infinity",
    "CRV": "curve-dao-token",
    "COMP": "compound-governance-token",
    "SNX": "havven",
}


def score_coin(row: dict) -> tuple[float | None, list[str]]:
    mcap, vol, rank = row.get("market_cap"), row.get("total_volume"), row.get("market_cap_rank")
    circ, total = row.get("circulating_supply"), row.get("total_supply") or row.get("max_supply")
    if not mcap:
        return None, []
    pts, why = 0, []
    if rank:
        pts += 1 if rank <= 10 else -1 if rank > 50 else 0
        why.append(f"CoinGecko: rang po kapitalizaciji #{rank}")
    if vol:
        liq = vol / mcap
        pts += 0 if liq >= 0.02 else -1
        why.append(f"likvidnost: dnevni promet {liq * 100:.1f} % kapitalizacije")
    if circ and total:
        ratio = circ / total
        pts += -1 if ratio < 0.6 else 0
        why.append(f"u optjecaju {ratio * 100:.0f} % ukupne ponude" + (" (rizik otključavanja)" if ratio < 0.6 else ""))
    return float(max(-2, min(2, pts))), why


def refresh(client: httpx.Client | None = None) -> dict:
    s = get_settings()
    headers = {"User-Agent": "SmartTrade/1.0"}
    if s.coingecko_api_key:
        headers["x-cg-demo-api-key"] = s.coingecko_api_key
    out: dict = {"at": datetime.now(UTC).isoformat(), "coins": {}, "error": None}
    try:
        c = client or httpx.Client(timeout=20, headers=headers)
        r = c.get(URL, params={"vs_currency": "usd", "ids": ",".join(IDS.values()), "per_page": 250})
        r.raise_for_status()
        by_id = {row["id"]: row for row in r.json()}
        for sym, cid in IDS.items():
            if cid in by_id:
                row = by_id[cid]
                out["coins"][sym] = {
                    k: row.get(k)
                    for k in (
                        "market_cap",
                        "total_volume",
                        "market_cap_rank",
                        "circulating_supply",
                        "total_supply",
                        "max_supply",
                    )
                }
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        out["error"] = f"coingecko: {exc}"[:160]
        old = state.get("crypto_fund") or {}
        if old.get("coins"):  # keep the last good numbers (dated) instead of blanking crypto fundamentals for a day
            out["coins"], out["at"] = old["coins"], old["at"]
        out["failed_at"] = datetime.now(UTC).isoformat()
    state.put("crypto_fund", out)
    return out


def for_symbol(symbol: str) -> tuple[float | None, list[str]]:
    d = state.get("crypto_fund") or {}
    if d.get("at") and datetime.fromisoformat(d["at"]) < datetime.now(UTC) - timedelta(days=3):
        return None, []
    row = (d.get("coins") or {}).get(symbol.upper().removesuffix("USDT"))
    return score_coin(row) if row else (None, [])
