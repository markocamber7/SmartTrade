"""Twelve Data (free tier: 8 requests/min, 800/day). https://twelvedata.com/docs"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.services.providers.base import CandleDTO, MarketDataProvider, ProviderUnavailable, Throttle

_INTERVALS = {"1m": "1min", "5m": "5min", "15m": "15min", "1h": "1h", "4h": "4h", "1d": "1day"}


class TwelveDataProvider(MarketDataProvider):
    name = "twelvedata"
    base_url = "https://api.twelvedata.com"
    throttle = Throttle(8.0)  # stay under 8 requests / minute

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=15)

    def supports(self, symbol: str, asset_class: str) -> bool:
        return asset_class in {"stock", "etf", "metal", "fx"}  # index CFDs come from OANDA

    def get_candles(
        self, symbol: str, timeframe: str, limit: int, provider_symbol: str | None = None
    ) -> list[CandleDTO]:
        self.throttle.wait()
        try:
            r = self.client.get(
                f"{self.base_url}/time_series",
                params={
                    "symbol": provider_symbol or symbol,
                    "interval": _INTERVALS[timeframe],
                    "outputsize": min(limit, 5000),
                    "timezone": "UTC",
                    "apikey": self.api_key,
                },
            )
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailable(f"twelvedata: {exc}") from exc
        if data.get("status") != "ok":
            raise ProviderUnavailable(f"twelvedata: {data.get('message', 'error')}")
        out = []
        for v in reversed(data.get("values", [])):
            ts = datetime.fromisoformat(v["datetime"])
            ts = ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)
            out.append(
                CandleDTO(
                    ts,
                    float(v["open"]),
                    float(v["high"]),
                    float(v["low"]),
                    float(v["close"]),
                    float(v.get("volume") or 0),
                )
            )
        return out
