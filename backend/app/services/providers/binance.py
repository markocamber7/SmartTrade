"""Binance public market data (no API key). https://developers.binance.com/docs/binance-spot-api-docs"""

from __future__ import annotations

import time
from datetime import UTC, datetime

import httpx

from app.services.providers.base import CandleDTO, MarketDataProvider, ProviderUnavailable, Throttle

_INTERVALS = {"1m": "1m", "5m": "5m", "15m": "15m", "1h": "1h", "4h": "4h", "1d": "1d"}


class BinanceProvider(MarketDataProvider):
    name = "binance"
    base_url = "https://data-api.binance.vision"  # Binance public market-data endpoint (read-only)
    throttle = Throttle(0.25)  # far below the public weight limits

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=10)

    def supports(self, symbol: str, asset_class: str) -> bool:
        return asset_class == "crypto"

    def get_candles(
        self, symbol: str, timeframe: str, limit: int, provider_symbol: str | None = None
    ) -> list[CandleDTO]:
        self.throttle.wait()
        try:
            r = self.client.get(
                f"{self.base_url}/api/v3/klines",
                params={
                    "symbol": provider_symbol or symbol,
                    "interval": _INTERVALS[timeframe],
                    "limit": min(limit, 1000),
                },
            )
            r.raise_for_status()
            rows = r.json()
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise ProviderUnavailable(f"binance: {exc}") from exc
        now_ms = time.time() * 1000
        rows = [row for row in rows if row[6] < now_ms]  # closed candles only (no look-ahead in live signals)
        return [
            CandleDTO(
                datetime.fromtimestamp(row[0] / 1000, UTC),
                float(row[1]),
                float(row[2]),
                float(row[3]),
                float(row[4]),
                float(row[7]),
            )  # quote-asset volume
            for row in rows
        ]
