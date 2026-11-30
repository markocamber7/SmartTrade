"""Fundamental data behind a common interface (Finnhub free tier; demo otherwise)."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod

import httpx

from app.services.providers.base import ProviderUnavailable, Throttle

FIELDS = ("pe", "revenue_growth", "net_margin", "roe", "debt_to_equity")


class FundamentalsProvider(ABC):
    name = "base"
    is_demo = False

    @abstractmethod
    def metrics(self, symbol: str) -> dict: ...

    def source_url(self, symbol: str) -> str | None:
        return None


class FinnhubFundamentals(FundamentalsProvider):
    """https://finnhub.io/docs/api/company-basic-financials"""

    name = "finnhub"
    throttle = Throttle(1.1)

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=10)

    def metrics(self, symbol: str) -> dict:
        self.throttle.wait()
        try:
            r = self.client.get(
                "https://finnhub.io/api/v1/stock/metric",
                params={"symbol": symbol, "metric": "all", "token": self.api_key},
            )
            r.raise_for_status()
            m = r.json().get("metric", {}) or {}
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailable(f"finnhub: {exc}") from exc

        def pct(v):
            return None if v is None else float(v) / 100.0

        return {
            "pe": m.get("peTTM") or m.get("peBasicExclExtraTTM"),
            "revenue_growth": pct(m.get("revenueGrowthTTMYoy")),
            "net_margin": pct(m.get("netProfitMarginTTM")),
            "roe": pct(m.get("roeTTM")),
            "debt_to_equity": m.get("totalDebt/totalEquityQuarterly"),
        }

    def source_url(self, symbol: str) -> str | None:
        return f"https://finnhub.io/quote/{symbol}"


class DemoFundamentals(FundamentalsProvider):
    name = "demo"
    is_demo = True

    def metrics(self, symbol: str) -> dict:
        h = int(hashlib.sha256(symbol.encode()).hexdigest()[:8], 16)
        return {
            "pe": 10 + h % 40,
            "revenue_growth": ((h >> 4) % 40 - 10) / 100,
            "net_margin": ((h >> 8) % 35) / 100,
            "roe": ((h >> 12) % 40) / 100,
            "debt_to_equity": ((h >> 16) % 250) / 100,
        }
