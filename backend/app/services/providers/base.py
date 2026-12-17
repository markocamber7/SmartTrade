"""Common provider interfaces. Every external source sits behind one of these."""

from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime


class ProviderUnavailable(Exception):
    """Raised when a source cannot deliver data (network, auth, rate limit, unsupported symbol)."""


@dataclass(frozen=True)
class CandleDTO:
    ts: datetime  # bar open time, UTC
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


@dataclass
class NewsDTO:
    title: str
    url: str | None
    source: str
    published_at: datetime
    summary: str | None = None
    kind: str = "NEWS"  # BIG_NEWS | CALENDAR | NEWS | MARKET
    impact: str = "low"
    symbols: list[str] = field(default_factory=list)
    is_demo: bool = False


TIMEFRAME_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400}


# Set by bulk background jobs (refresh of every daily series): a source with a small daily allowance gives them only
# part of it, so the series people look at (signals, open charts) still get fresh candles late in the day.
BULK: ContextVar[bool] = ContextVar("bulk_fetch", default=False)


class Throttle:
    """Minimum interval between calls to respect free-tier rate limits (never bypass them)."""

    def __init__(self, min_interval_s: float) -> None:
        self.min_interval_s = min_interval_s
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            delta = time.monotonic() - self._last
            if delta < self.min_interval_s:
                time.sleep(self.min_interval_s - delta)
            self._last = time.monotonic()


class MarketDataProvider(ABC):
    name: str = "base"
    is_demo: bool = False

    @abstractmethod
    def supports(self, symbol: str, asset_class: str) -> bool: ...

    @abstractmethod
    def get_candles(
        self, symbol: str, timeframe: str, limit: int, provider_symbol: str | None = None
    ) -> list[CandleDTO]: ...


class NewsProvider(ABC):
    name: str = "base"
    is_demo: bool = False

    @abstractmethod
    def fetch(self) -> list[NewsDTO]: ...
