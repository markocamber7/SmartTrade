"""Broker prices from the read-only MT5 DEMO bridge (scripts/mt5_bridge.py → /api/mt5/ingest).

Used for a symbol only while the bridge keeps sending it; otherwise the next source (Twelve Data, OANDA…) answers.
These are real broker prices from a demo account, not synthetic DEMO data.
"""

from __future__ import annotations

from app.services import mt5_data
from app.services.providers.base import CandleDTO, MarketDataProvider, ProviderUnavailable


class MT5Provider(MarketDataProvider):
    name = "mt5"
    is_demo = False
    direct = True  # local files: read on demand, no DB cache needed

    def supports(self, symbol: str, asset_class: str) -> bool:
        return mt5_data.fresh(symbol.upper())

    def get_candles(
        self, symbol: str, timeframe: str, limit: int, provider_symbol: str | None = None
    ) -> list[CandleDTO]:
        df = mt5_data.candles(symbol.upper(), timeframe, limit)
        if df.empty:
            raise ProviderUnavailable(f"MT5: nema svijeća za {symbol} {timeframe}")
        return [
            CandleDTO(t.to_pydatetime(), float(r.open), float(r.high), float(r.low), float(r.close), float(r.volume))
            for t, r in df.iterrows()
        ]
