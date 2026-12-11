"""News / calendar adapters behind the common ``NewsProvider`` interface."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime

import feedparser
import httpx
import numpy as np

from app.services.providers.base import NewsDTO, NewsProvider, ProviderUnavailable

# Official press feeds (central banks, SEC): macro-relevant, medium impact.
DEFAULT_RSS_FEEDS: dict[str, str] = {
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "ECB": "https://www.ecb.europa.eu/rss/press.html",
    "Bank of England": "https://www.bankofengland.co.uk/rss/news",
}
# Public market headline feeds offered for RSS readers (headline + link to the publisher; low impact).
MARKET_RSS_FEEDS: dict[str, str] = {
    "CNBC Markets": "https://www.cnbc.com/id/10000664/device/rss/rss.html",
    "CNBC Top News": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
    "MarketWatch": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "MarketWatch Markets": "https://feeds.content.dowjones.io/public/rss/mw_marketpulse",
    "Yahoo Finance": "https://finance.yahoo.com/news/rssindex",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "SEC": "https://www.sec.gov/news/pressreleases.rss",
}
OFFICIAL = set(DEFAULT_RSS_FEEDS) | {"SEC"}


def _parse_dt(value: str | None) -> datetime:
    if not value:
        return datetime.now(UTC)
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return datetime.now(UTC)
    return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)


class RssNewsProvider(NewsProvider):
    name = "rss"

    def __init__(self, feeds: dict[str, str] | None = None, client: httpx.Client | None = None) -> None:
        self.feeds = feeds or {**DEFAULT_RSS_FEEDS, **MARKET_RSS_FEEDS}
        self.feed_status: dict[str, str] = {}
        self.client = client or httpx.Client(timeout=10, headers={"User-Agent": "SmartTrade/0.1 (RSS reader)"})

    def fetch(self) -> list[NewsDTO]:
        out: list[NewsDTO] = []
        errors = []
        for source, url in self.feeds.items():
            try:
                r = self.client.get(url)
                r.raise_for_status()
            except httpx.HTTPError as exc:
                errors.append(f"{source}: {exc}")
                self.feed_status[source] = f"greška: {exc}"[:160]
                continue
            feed = feedparser.parse(r.content)
            self.feed_status[source] = f"ok ({len(feed.entries)})"
            official = source in OFFICIAL
            for e in feed.entries[:30]:
                out.append(
                    NewsDTO(
                        title=re.sub(r"\s+", " ", e.get("title", "")).strip(),
                        url=e.get("link"),
                        source=source,
                        published_at=_parse_dt(e.get("published") or e.get("updated")),
                        summary=re.sub(r"<[^>]+>", "", e.get("summary", ""))[:500] or None,
                        kind="NEWS",
                        impact="medium" if official else "low",
                        symbols=["MACRO"] if official and source != "SEC" else [],
                    )
                )
        if errors and not out:
            raise ProviderUnavailable("; ".join(errors))
        return out


class FinnhubNewsProvider(NewsProvider):
    """https://finnhub.io/docs/api/market-news (free tier: 60 calls/min)."""

    name = "finnhub"

    def __init__(self, api_key: str, symbols: list[str] | None = None, client: httpx.Client | None = None) -> None:
        self.api_key = api_key
        self.symbols = symbols or []
        self.client = client or httpx.Client(timeout=10)

    def fetch(self) -> list[NewsDTO]:
        out: list[NewsDTO] = []
        try:
            rows = []
            for cat in ("general", "forex", "crypto"):
                r = self.client.get("https://finnhub.io/api/v1/news", params={"category": cat, "token": self.api_key})
                r.raise_for_status()
                rows += r.json()[:40]
            today = datetime.now(UTC).date()
            for sym in self.symbols[:10]:
                rr = self.client.get(
                    "https://finnhub.io/api/v1/company-news",
                    params={
                        "symbol": sym,
                        "from": (today - timedelta(days=2)).isoformat(),
                        "to": today.isoformat(),
                        "token": self.api_key,
                    },
                )
                if rr.status_code == 200:
                    for row in rr.json()[:10]:
                        row["_symbol"] = sym
                        rows.append(row)
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailable(f"finnhub: {exc}") from exc
        for row in rows:
            out.append(
                NewsDTO(
                    title=row.get("headline", "").strip(),
                    url=row.get("url"),
                    source=row.get("source") or "Finnhub",
                    published_at=datetime.fromtimestamp(int(row.get("datetime", 0)), UTC),
                    summary=(row.get("summary") or "")[:500] or None,
                    symbols=[row["_symbol"]] if row.get("_symbol") else [],
                )
            )
        return out


class ForexFactoryCalendarProvider(NewsProvider):
    """Weekly economic calendar JSON published by Forex Factory (public, no key)."""

    name = "calendar"
    url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=10, headers={"User-Agent": "SmartTrade/0.1"})

    MIN_GAP_S = 3 * 3600  # the file changes about once a week; the source answers 429 to frequent readers
    BACKOFF_S = 2 * 3600
    status_note: str | None = None

    def fetch(self) -> list[NewsDTO]:
        import time

        from app.core import state

        st = state.get("ff_calendar") or {}
        now = time.time()
        last_ok = st.get("ok_at")
        when = datetime.fromtimestamp(float(last_ok), UTC).astimezone().strftime("%d.%m. %H:%M") if last_ok else None
        if now < float(st.get("pause_until", 0)) or (last_ok and now - float(last_ok) < self.MIN_GAP_S):
            # events already in the database stay; reading again would only get us blocked
            self.status_note = f"ok · zadnje čitanje {when}" if when else "čeka (izvor ograničava čitanje)"
            return []
        try:
            r = self.client.get(self.url)
            if r.status_code == 429:
                state.put("ff_calendar", {**st, "pause_until": now + self.BACKOFF_S})
                if last_ok:
                    self.status_note = f"ok · izvor traži pauzu (429), kalendar od {when} ostaje"
                    return []
                raise ProviderUnavailable("calendar: izvor ograničava čitanje (429), novi pokušaj za 2 h")
            r.raise_for_status()
            rows = r.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderUnavailable(f"calendar: {exc}") from exc
        state.put("ff_calendar", {"ok_at": now, "pause_until": 0})
        self.status_note = None
        out = []
        for row in rows:
            impact = {"High": "high", "Medium": "medium"}.get(row.get("impact", ""), "low")
            if impact == "low":
                continue
            ccy = row.get("country", "")
            details = ", ".join(f"{k}: {row[k]}" for k in ("forecast", "previous") if row.get(k))
            out.append(
                NewsDTO(
                    title=f"{ccy}: {row.get('title', '')}",
                    url="https://www.forexfactory.com/calendar",
                    source="Forex Factory",
                    published_at=_parse_dt(row.get("date")),
                    summary=details or None,
                    kind="CALENDAR",
                    impact=impact,
                    symbols=["MACRO", ccy],
                )
            )
        return out


class DemoNewsProvider(NewsProvider):
    name = "demo"
    is_demo = True

    TEMPLATES = [
        ("BIG_NEWS", "high", ["MACRO", "USD"], "Fed ostavio kamatne stope nepromijenjenima (DEMO)"),
        ("CALENDAR", "high", ["MACRO", "USD"], "USD: CPI m/m (DEMO)"),
        ("CALENDAR", "medium", ["MACRO", "EUR"], "EUR: ECB govor predsjednice (DEMO)"),
        ("NEWS", "medium", ["AAPL"], "Apple najavio novi proizvod (DEMO)"),
        ("NEWS", "low", ["NVDA"], "NVIDIA: analitičari mijenjaju procjene (DEMO)"),
        ("NEWS", "medium", ["BTCUSDT"], "Bitcoin: priljevi u ETF-ove (DEMO)"),
        ("MARKET", "medium", ["XAUUSD"], "Zlato se približava rekordnoj razini (DEMO)"),
    ]

    def __init__(self, now: datetime | None = None) -> None:
        self.now = now

    def fetch(self) -> list[NewsDTO]:
        now = self.now or datetime.now(UTC)
        hour = now.replace(minute=0, second=0, microsecond=0)
        rng = np.random.default_rng(int(hour.timestamp()) // 3600)
        out = []
        for i, (kind, impact, syms, title) in enumerate(self.TEMPLATES):
            offset = timedelta(minutes=int(rng.integers(0, 600)))
            when = hour + timedelta(hours=2) if kind == "CALENDAR" else hour - offset
            out.append(
                NewsDTO(
                    title=title,
                    url=None,
                    source="DEMO",
                    published_at=when,
                    kind=kind,
                    impact=impact,
                    symbols=syms,
                    summary="Ovo je demo vijest, ne stvarna.",
                    is_demo=True,
                )
            )
            if i > 5:
                break
        return out
