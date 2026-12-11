"""Deterministic synthetic data. ALWAYS labelled "DEMO PODACI" in the UI — never presented as real."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

import numpy as np

from app.services.providers.base import TIMEFRAME_SECONDS, CandleDTO, MarketDataProvider

_BASE = {
    "AAPL": 190.0,
    "MSFT": 420.0,
    "NVDA": 120.0,
    "AMZN": 185.0,
    "GOOGL": 170.0,
    "META": 500.0,
    "TSLA": 240.0,
    "JPM": 200.0,
    "XOM": 115.0,
    "KO": 62.0,
    "SPY": 560.0,
    "QQQ": 480.0,
    "VWCE": 120.0,
    "GLD": 230.0,
    "XAUUSD": 2400.0,
    "XAGUSD": 30.0,
    "BTCUSDT": 65000.0,
    "ETHUSDT": 3200.0,
    "EURUSD": 1.08,
    "US500": 6000.0,
    "US100": 21000.0,
    "US30": 44000.0,
    "DE40": 20000.0,
    "UK100": 8300.0,
    "GBPUSD": 1.27,
    "JP225": 39000.0,
    "USDJPY": 150.0,
    "AUDUSD": 0.66,
    "USDCAD": 1.36,
    "USDCHF": 0.88,
    "NZDUSD": 0.60,
}
_VOL = {"stock": 0.018, "etf": 0.010, "metal": 0.010, "crypto": 0.035, "fx": 0.005, "index": 0.011}


def _seed(*parts: object) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)


class DemoProvider(MarketDataProvider):
    name = "demo"
    is_demo = True

    def __init__(self, asset_classes: dict[str, str] | None = None, now: datetime | None = None) -> None:
        self.asset_classes = asset_classes or {}
        self._now = now

    def supports(self, symbol: str, asset_class: str) -> bool:
        return True

    def get_candles(
        self, symbol: str, timeframe: str, limit: int, provider_symbol: str | None = None
    ) -> list[CandleDTO]:
        step = TIMEFRAME_SECONDS[timeframe]
        now = self._now or datetime.now(UTC)
        end = datetime.fromtimestamp((int(now.timestamp()) // step) * step, UTC) - timedelta(seconds=step)
        n = max(limit, 1200)  # fixed length: the same candle never changes with the requested limit
        anchor = end.date().isoformat() if timeframe != "1d" else "fixed"
        rng = np.random.default_rng(_seed(symbol, timeframe, anchor))
        daily_vol = _VOL.get(self.asset_classes.get(symbol, "stock"), 0.015)
        vol = daily_vol * np.sqrt(step / 86400)
        drift = rng.normal(0.0002, 0.0003) * (step / 86400)
        rets = rng.normal(drift, vol, n)
        closes = _BASE.get(symbol, 100.0) * np.exp(np.cumsum(rets) - rets.sum() * 0.5)
        if timeframe != "1d":
            # intraday demo series end at the daily demo close so every timeframe shows the same price region
            daily = self.get_candles(symbol, "1d", 1200)
            closes = closes * (daily[-1].close / closes[-1])
        opens = np.concatenate([[closes[0] / np.exp(rets[0])], closes[:-1]])
        wig = np.abs(rng.normal(0, vol * 0.6, (2, n)))
        highs = np.maximum(opens, closes) * (1 + wig[0])
        lows = np.minimum(opens, closes) * (1 - wig[1])
        volume = rng.lognormal(15, 0.4, n)
        start = end - timedelta(seconds=step * (n - 1))
        keep = range(n - max(limit, 2), n)
        return [
            CandleDTO(
                start + timedelta(seconds=step * i),
                float(opens[i]),
                float(highs[i]),
                float(lows[i]),
                float(closes[i]),
                float(volume[i]),
            )
            for i in keep
        ]
