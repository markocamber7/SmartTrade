"""Congress trades: Periodic Transaction Reports (PTR) from the Clerk of the U.S. House of Representatives.

The Clerk publishes a yearly ZIP with an XML index of all financial disclosure filings
(https://disclosures-clerk.house.gov/public_disc/financial-pdfs/<YEAR>FD.zip). Filing type "P" is a PTR: a member
reporting a stock purchase or sale. Each PTR is a PDF; this module lists the filings (member, district, date, link)
and stores them as news items of kind CONGRESS. The individual transactions inside the PDFs are not parsed here.
Trades are reported up to 45 days late: public information, not inside information, and no signal by itself.
"""

from __future__ import annotations

import io
import zipfile
from datetime import UTC, datetime, timedelta
from typing import Any
from xml.etree import ElementTree as ET

import httpx
from sqlalchemy.orm import Session

from app.services.providers.base import NewsDTO, ProviderUnavailable

INDEX_URL = "https://disclosures-clerk.house.gov/public_disc/financial-pdfs/{year}FD.zip"
PDF_URL = "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/{year}/{doc}.pdf"


def parse_index(xml_bytes: bytes, year: int, since: datetime) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    out: list[dict[str, Any]] = []
    for m in root.iter("Member"):
        if (m.findtext("FilingType") or "").strip() != "P":
            continue
        try:
            d = datetime.strptime((m.findtext("FilingDate") or "").strip(), "%m/%d/%Y").replace(tzinfo=UTC)
        except ValueError:
            continue
        if d < since:
            continue
        doc = (m.findtext("DocID") or "").strip()
        name = " ".join(x for x in ((m.findtext("First") or "").strip(), (m.findtext("Last") or "").strip()) if x)
        out.append(
            {
                "name": name,
                "last": (m.findtext("Last") or "").strip(),
                "district": (m.findtext("StateDst") or "").strip(),
                "date": d,
                "doc": doc,
                "url": PDF_URL.format(year=year, doc=doc),
            }
        )
    out.sort(key=lambda x: x["date"], reverse=True)
    return out


def fetch_filings(days: int = 60, client: httpx.Client | None = None) -> list[dict]:
    c = client or httpx.Client(timeout=30, headers={"User-Agent": "SmartTrade/1.0"})
    since = datetime.now(UTC) - timedelta(days=days)
    out: list[dict] = []
    for year in sorted({since.year, datetime.now(UTC).year}):
        try:
            r = c.get(INDEX_URL.format(year=year))
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                name = next(n for n in z.namelist() if n.lower().endswith(".xml"))
                out += parse_index(z.read(name), year, since)
        except (httpx.HTTPError, zipfile.BadZipFile, StopIteration, ET.ParseError) as exc:
            raise ProviderUnavailable(f"house clerk: {exc}") from exc
    return out


def to_news(f: dict) -> NewsDTO:
    return NewsDTO(
        title=f"Kongres: {f['name']} ({f['district']}) predao/la izvještaj o trgovanju dionicama, PTR {f['doc']}",
        url=f["url"],
        source="House Clerk",
        published_at=f["date"],
        summary="Periodic Transaction Report (javna objava; transakcije su u PDF-u, do 45 dana kasnije).",
        kind="CONGRESS",
        impact="low",
    )


def refresh(db: Session) -> dict:
    from app.core import state
    from app.core.config import get_settings
    from app.services.news import ingest

    if not get_settings().enable_congress:
        return {"status": "isključeno (ENABLE_CONGRESS=false)", "new": 0}
    try:
        filings = fetch_filings()
    except ProviderUnavailable as exc:
        res = {"status": f"nedostupno: {exc}"[:200], "new": 0}
        state.put("congress_refresh", {**res, "at": datetime.now(UTC).isoformat()})
        return res
    new = ingest(db, [to_news(f) for f in filings])
    res = {"status": "ok", "filings": len(filings), "new": len(new)}
    state.put("congress_refresh", {**res, "at": datetime.now(UTC).isoformat()})
    return res
