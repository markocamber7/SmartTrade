"""Default instrument catalog (watchlist + scanner universe)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Instrument

CRYPTO_TREND_EXTRA = [
    "BNB",
    "SOL",
    "XRP",
    "ADA",
    "DOGE",
    "TRX",
    "LINK",
    "AVAX",
    "DOT",
    "LTC",
    "BCH",
    "XLM",
    "ATOM",
    "ETC",
    "FIL",
    "NEAR",
    "UNI",
    "AAVE",
    "ICP",
    "HBAR",
    "ALGO",
    "VET",
    "EGLD",
    "THETA",
    "XTZ",
    "NEO",
    "IOTA",
    "ZEC",
    "DASH",
    "KAVA",
    "RUNE",
    "LDO",
    "IMX",
    "GRT",
    "SAND",
    "MANA",
    "AXS",
    "CRV",
    "COMP",
    "SNX",
]

DEFAULT_INSTRUMENTS: list[dict] = [
    {"symbol": "AAPL", "name": "Apple Inc.", "asset_class": "stock"},
    {"symbol": "MSFT", "name": "Microsoft Corp.", "asset_class": "stock"},
    {"symbol": "NVDA", "name": "NVIDIA Corp.", "asset_class": "stock"},
    {"symbol": "AMZN", "name": "Amazon.com Inc.", "asset_class": "stock", "in_watchlist": False},
    {"symbol": "GOOGL", "name": "Alphabet Inc.", "asset_class": "stock", "in_watchlist": False},
    {"symbol": "META", "name": "Meta Platforms", "asset_class": "stock", "in_watchlist": False},
    {"symbol": "TSLA", "name": "Tesla Inc.", "asset_class": "stock", "in_watchlist": False},
    {"symbol": "JPM", "name": "JPMorgan Chase", "asset_class": "stock", "in_watchlist": False},
    {"symbol": "XOM", "name": "Exxon Mobil", "asset_class": "stock", "in_watchlist": False},
    {"symbol": "KO", "name": "Coca-Cola Co.", "asset_class": "stock", "in_watchlist": False},
    {"symbol": "SPY", "name": "SPDR S&P 500 ETF", "asset_class": "etf"},
    {"symbol": "QQQ", "name": "Invesco QQQ (Nasdaq-100)", "asset_class": "etf", "in_watchlist": False},
    {"symbol": "VWCE", "name": "Vanguard FTSE All-World", "asset_class": "etf", "currency": "EUR"},
    {"symbol": "GLD", "name": "SPDR Gold Shares", "asset_class": "etf", "in_watchlist": False},
    {"symbol": "XAUUSD", "name": "Zlato (XAU/USD)", "asset_class": "metal", "provider_symbol": "XAU/USD"},
    {"symbol": "BTCUSDT", "name": "Bitcoin", "asset_class": "crypto"},
    {"symbol": "ETHUSDT", "name": "Ethereum", "asset_class": "crypto"},
    *[{"symbol": f"{c}USDT", "name": c, "asset_class": "crypto", "in_watchlist": False} for c in CRYPTO_TREND_EXTRA],
    {"symbol": "EURUSD", "name": "EUR/USD", "asset_class": "fx", "provider_symbol": "EUR/USD"},
    {"symbol": "GBPUSD", "name": "GBP/USD", "asset_class": "fx", "provider_symbol": "GBP/USD"},
]


def seed_instruments(db: Session) -> None:
    for spec in DEFAULT_INSTRUMENTS:
        if db.get(Instrument, spec["symbol"]) is None:
            db.add(Instrument(**{"in_watchlist": True, "currency": "USD", **spec}))
    db.commit()
