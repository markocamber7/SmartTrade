"""Which news belongs to which instrument: one keyword map used at ingest (tags) and when reading (detail screens).

Indices and ETFs get the market words their prices react to (e.g. US500/SPY: "s&p", "wall street", Fed, CPI);
currencies their central banks; gold/silver the metal and the Fed; crypto the coin name. High-impact macro events
(central banks, calendar) are added for instruments that react to them.
"""

from __future__ import annotations

import re

US_MACRO = ["fed ", "fomc", "powell", "inflation", "cpi", "payrolls", "jobs report", "treasury yields", "recession"]
US_STOCKS = ["s&p", "wall street", "stocks", "stock market", "equities", "us stocks", "u.s. stocks"]
GROUPS: dict[str, list[str]] = {
    "US500": US_STOCKS + US_MACRO,
    "US100": ["nasdaq", "tech stocks", "big tech", "megacap", "semiconductor", "chipmaker", "ai stocks"] + US_MACRO,
    "US30": ["dow jones", "the dow", "blue-chip", "blue chip"] + US_MACRO,
    "DE40": ["dax", "german stocks", "germany", "frankfurt", "ecb", "lagarde", "euro zone", "eurozone"],
    "UK100": ["ftse", "london stocks", "uk stocks", "bank of england", "boe", "britain", "u.k."],
    "IWM": ["russell 2000", "small caps", "small-cap"] + US_MACRO,
    "EFA": ["global stocks", "european stocks", "japan stocks", "nikkei", "stoxx"],
    "EEM": ["emerging markets", "emerging-market", "china stocks", "hang seng", "india stocks"],
    "VT": ["global stocks", "world stocks", "msci world"] + US_STOCKS,
    "VWCE": ["global stocks", "world stocks", "msci world", "all-world"] + US_STOCKS,
    "XLF": ["banks", "bank stocks", "financials", "jpmorgan", "goldman"],
    "XLE": ["oil", "crude", "opec", "energy stocks", "brent", "wti"],
    "XLV": ["healthcare", "health care", "pharma", "drugmaker", "fda"],
    "SMH": ["semiconductor", "chipmaker", "chip stocks", "nvidia", "tsmc", "asml"],
    "XLK": ["tech stocks", "big tech", "technology stocks", "software"],
    "TLT": ["treasury", "treasuries", "bond yields", "10-year yield", "bonds"] + US_MACRO,
    "VNQ": ["real estate", "reit", "housing", "mortgage rates"],
    "GLD": ["gold", "bullion"] + US_MACRO,
    "XAUUSD": ["gold", "bullion", "zlato"] + US_MACRO,
    "SLV": ["silver"],
    "XAGUSD": ["silver"],
    "BTCUSDT": ["bitcoin", "btc", "crypto", "spot etf"],
    "ETHUSDT": ["ethereum", "ether", "crypto"],
}
for _etf, _idx in (("SPY", "US500"), ("VOO", "US500"), ("VTI", "US500"), ("QQQ", "US100")):
    GROUPS[_etf] = GROUPS[_idx]
CCY = {
    "USD": ["fed ", "fomc", "powell", "dollar", "u.s.", "united states", "treasury", "payrolls", "cpi"],
    "EUR": ["ecb", "lagarde", "euro", "eurozone", "euro area"],
    "GBP": ["bank of england", "boe", "sterling", "pound", "uk "],
    "JPY": ["boj", "bank of japan", "yen"],
}
CRYPTO_NAMES = {
    "BNB": "bnb",
    "SOL": "solana",
    "XRP": "xrp",
    "ADA": "cardano",
    "DOGE": "dogecoin",
    "TRX": "tron",
    "LINK": "chainlink",
    "AVAX": "avalanche",
    "DOT": "polkadot",
    "LTC": "litecoin",
    "BCH": "bitcoin cash",
    "XLM": "stellar",
    "ATOM": "cosmos",
    "ETC": "ethereum classic",
    "FIL": "filecoin",
    "NEAR": "near protocol",
    "UNI": "uniswap",
    "AAVE": "aave",
    "ICP": "internet computer",
    "HBAR": "hedera",
    "ALGO": "algorand",
}
MACRO_REACTIVE = ("fx", "metal", "index", "etf")


def words_for(symbol: str, asset_class: str, name: str = "") -> list[str]:
    s = symbol.upper()
    if s in GROUPS:
        return GROUPS[s]
    if asset_class in ("fx", "metal") and len(s) == 6:
        return CCY.get(s[:3], []) + CCY.get(s[3:], []) + (["gold"] if s.startswith("XAU") else [])
    if asset_class == "crypto":
        base = s.removesuffix("USDT")
        return [CRYPTO_NAMES.get(base, base.lower() + " ")]
    if asset_class == "stock":
        first = name.split()[0].lower().strip(".,") if name else ""
        return [w for w in (first if len(first) > 3 else "", f"({s.lower()})", f" {s.lower()} ") if w]
    if asset_class == "etf":
        return [f" {s.lower()} "] + (US_STOCKS if s in ("SPY", "VOO", "VTI", "QQQ") else [])
    return []


def matches(text: str, words: list[str]) -> bool:
    t = f" {text.lower()} "
    for w in words:
        if not w:
            continue
        if w.endswith(" ") or w.startswith(" ") or not w[0].isalnum():
            if w in t:
                return True
        elif re.search(rf"(?<![a-z]){re.escape(w)}", t):
            return True
    return False


def is_linked(
    item_symbols: list[str] | None, kind: str, impact: str, text: str, symbol: str, asset_class: str, name: str
) -> bool:
    if symbol in (item_symbols or []):
        return True
    if matches(text, words_for(symbol, asset_class, name)):
        return True
    # high-impact macro (central banks, calendar) moves currencies, metals, indices and broad ETFs
    return asset_class in MACRO_REACTIVE and impact == "high" and kind in ("CALENDAR", "BIG_NEWS")
