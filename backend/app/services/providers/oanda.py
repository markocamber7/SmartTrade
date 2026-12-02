"""OANDA v20 REST (practice account, read-only market data — never used for orders).

https://developer.oanda.com/rest-live-v20/instrument-ep/
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.services.providers.base import CandleDTO, MarketDataProvider, ProviderUnavailable, Throttle

_GRAN = {"1m": "M1", "5m": "M5", "15m": "M15", "1h": "H1", "4h": "H4", "1d": "D"}


def to_oanda_instrument(symbol: str) -> str:
    s = symbol.replace("/", "").upper()
    return f"{s[:3]}_{s[3:]}"


def oanda_name(symbol: str, provider_symbol: str | None) -> str:
    """Index CFDs carry their OANDA name (e.g. SPX500_USD) as provider_symbol; FX/metals are derived from the symbol."""
    if provider_symbol and "_" in provider_symbol:
        return provider_symbol
    return to_oanda_instrument(symbol)


def parse_rfc3339(value: str) -> datetime:
    """Parse OANDA timestamps like 2024-01-02T10:05:00.000000000Z (nanoseconds) into aware UTC."""
    value = value.rstrip("Z")
    if "." in value:
        head, frac = value.split(".", 1)
        value = f"{head}.{frac[:6]}"
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


class OandaProvider(MarketDataProvider):
    name = "oanda"
    throttle = Throttle(0.1)

    def __init__(self, api_key: str, env: str = "practice", client: httpx.Client | None = None) -> None:
        self.base_url = "https://api-fxpractice.oanda.com" if env == "practice" else "https://api-fxtrade.oanda.com"
        self.client = client or httpx.Client(timeout=10, headers={"Authorization": f"Bearer {api_key}"})

    def supports(self, symbol: str, asset_class: str) -> bool:
        return asset_class in {"fx", "metal", "index"}

    def get_candles(
        self, symbol: str, timeframe: str, limit: int, provider_symbol: str | None = None
    ) -> list[CandleDTO]:
        self.throttle.wait()
        try:
            r = self.client.get(
                f"{self.base_url}/v3/instruments/{oanda_name(symbol, provider_symbol)}/candles",
                # "B" = bid prices, same convention as the HistData backtest data
                params={"granularity": _GRAN[timeframe], "count": min(limit, 5000), "price": "B"},
            )
            r.raise_for_status()
            data = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailable(f"oanda: {exc}") from exc
        out = []
        for c in data.get("candles", []):
            if not c.get("complete", False):
                continue  # only closed candles -> no look-ahead in the live engine
            b = c["bid"]
            out.append(
                CandleDTO(
                    parse_rfc3339(c["time"]),
                    float(b["o"]),
                    float(b["h"]),
                    float(b["l"]),
                    float(b["c"]),
                    float(c["volume"]),
                )
            )
        return out
