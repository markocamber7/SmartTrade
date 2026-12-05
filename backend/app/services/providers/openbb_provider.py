"""Optional OpenBB Platform adapter (https://github.com/OpenBB-finance/OpenBB).

Enabled with ENABLE_OPENBB=true and `pip install openbb` (large dependency, not installed by default). OpenBB itself
routes requests to a data provider chosen with OPENBB_PROVIDER (e.g. "fmp", "polygon", "tiingo" with their keys, or
"yfinance"). Note: "yfinance" reads Yahoo Finance's unofficial endpoints; check its terms before using it.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.services.providers.base import TIMEFRAME_SECONDS, CandleDTO, MarketDataProvider, ProviderUnavailable

_INTERVAL = {"1m": "1m", "5m": "5m", "15m": "15m", "1h": "1h", "4h": "1h", "1d": "1d"}


class OpenBBProvider(MarketDataProvider):
    name = "openbb"

    def __init__(self, provider: str, obb: Any | None = None) -> None:
        self.provider = provider
        self._obb = obb

    @property
    def obb(self) -> Any:
        if self._obb is None:
            try:
                from openbb import obb  # type: ignore[import-not-found]
            except ImportError as exc:
                raise ProviderUnavailable("openbb nije instaliran (pip install openbb)") from exc
            self._obb = obb
        return self._obb

    def supports(self, symbol: str, asset_class: str) -> bool:
        return asset_class in ("stock", "etf", "index")

    def get_candles(
        self, symbol: str, timeframe: str, limit: int, provider_symbol: str | None = None
    ) -> list[CandleDTO]:
        step = TIMEFRAME_SECONDS[timeframe]
        start = (datetime.now(UTC) - timedelta(seconds=step * limit * 2 + 86400 * 5)).date().isoformat()
        try:
            res = self.obb.equity.price.historical(
                provider_symbol or symbol, start_date=start, interval=_INTERVAL[timeframe], provider=self.provider
            )
            rows = res.to_df().reset_index().to_dict("records")
        except ProviderUnavailable:
            raise
        except Exception as exc:  # OpenBB raises provider-specific errors
            raise ProviderUnavailable(f"openbb/{self.provider}: {exc}") from exc
        out = []
        for r in rows:
            ts = r.get("date")
            if ts is None:
                continue
            ts = datetime.fromisoformat(str(ts)) if not isinstance(ts, datetime) else ts
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=UTC)
            out.append(
                CandleDTO(
                    ts,
                    float(r["open"]),
                    float(r["high"]),
                    float(r["low"]),
                    float(r["close"]),
                    float(r.get("volume") or 0),
                )
            )
        if timeframe == "4h":  # OpenBB has no 4h interval for most providers: aggregate 1h bars
            agg: list[CandleDTO] = []
            for c in out:
                key = c.ts.replace(hour=c.ts.hour - c.ts.hour % 4, minute=0, second=0, microsecond=0)
                if agg and agg[-1].ts == key:
                    b = agg[-1]
                    agg[-1] = CandleDTO(
                        b.ts, b.open, max(b.high, c.high), min(b.low, c.low), c.close, b.volume + c.volume
                    )
                else:
                    agg.append(CandleDTO(key, c.open, c.high, c.low, c.close, c.volume))
            out = agg
        return out[-limit:]
