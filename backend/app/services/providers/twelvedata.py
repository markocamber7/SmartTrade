"""Twelve Data (free tier: 8 requests/min, 800/day). https://twelvedata.com/docs"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.services.providers.base import BULK, CandleDTO, MarketDataProvider, ProviderUnavailable, Throttle

RESERVE = 20  # stop a little before the provider's own count (clocks and retries differ slightly)
BULK_SHARE = 0.6  # bulk refreshes of every daily series may use at most this part of the day's allowance
RESET_TEXT = "nastavlja se u ponoć UTC (01:00 zimi / 02:00 ljeti po našem vremenu)"


def _day() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")  # Twelve Data counts credits per UTC day


def usage() -> dict:
    """{"used", "limit", "exhausted", "last_error"} for today (shown on Pouzdanost podataka)."""
    from app.core import state
    from app.core.config import get_settings

    limit = get_settings().twelvedata_daily_limit
    used = int(state.get(f"td_used:{_day()}") or 0)
    st = state.get("td_status") or {}
    return {
        "used": used,
        "limit": limit,
        "exhausted": used >= limit - RESERVE,
        "last_error": st.get("error") if st.get("day") == _day() else None,
    }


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
        from app.core import state
        from app.core.config import get_settings

        limit = get_settings().twelvedata_daily_limit
        key = f"td_used:{_day()}"
        used = int(state.get(key) or 0)
        if used >= limit - RESERVE:
            raise ProviderUnavailable(f"Twelve Data: dnevni limit ({limit} poziva) je potrošen; {RESET_TEXT}")
        if BULK.get() and used >= limit * BULK_SHARE:
            raise ProviderUnavailable("Twelve Data: ostatak dnevnog limita čuva se za signale i otvorene chartove")
        self.throttle.wait()
        state.incr(key)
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
            msg = str(data.get("message", "error"))
            if "credits" in msg.lower() or data.get("code") == 429:
                if "current day" in msg.lower() or "daily" in msg.lower():
                    state.put(key, limit)  # the provider says the day is used up: believe it until midnight UTC
                    msg = f"dnevni limit ({limit} poziva) je potrošen; {RESET_TEXT}"
                else:
                    msg = "previše poziva u minuti (besplatno: 8/min); pokušat će ponovno"
            state.put("td_status", {"day": _day(), "error": msg[:200]})
            raise ProviderUnavailable(f"Twelve Data: {msg}"[:240])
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
