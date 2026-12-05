"""Real US macro release times from the public FRED release calendar (no key), saved to data/fundamental/.

FRED lists release times in US Central time (CPI "7:30 am" = 08:30 New York). Only 2025 onward is published
on the calendar page, so the event sample starts in 2025. Nothing here is estimated or filled in: a release
that is not on the calendar is simply not in the file.

    PYTHONPATH=. python -m lab.fundamental_data            # fetch 2025..current year, write the JSON
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "data" / "fundamental" / "release_dates.json"
CT = ZoneInfo("America/Chicago")

# key -> (FRED release id, Croatian label, FRED series of the headline value or None, transform)
RELEASES: dict[str, tuple[int, str, str | None, str]] = {
    "cpi": (10, "CPI (inflacija potrošačkih cijena)", "CPIAUCSL", "pct_mom"),
    "core_cpi": (10, "Temeljni CPI (bez hrane i energije)", "CPILFESL", "pct_mom"),
    "ppi": (46, "PPI (cijene proizvođača)", "PPIFIS", "pct_mom"),
    "nfp": (50, "NFP (nova radna mjesta)", "PAYEMS", "diff"),
    "retail": (9, "Maloprodaja", "RSAFS", "pct_mom"),
    "gdp": (53, "BDP (GDP)", None, ""),
    "pce": (54, "PCE (osobni dohodak i potrošnja)", "PCEPI", "pct_mom"),
    "jolts": (192, "JOLTS (otvorena radna mjesta)", "JTSJOL", "diff"),
    "claims": (180, "Zahtjevi za naknadu (tjedno)", "ICSA", "level"),
    "fomc_sep": (326, "FOMC odluka (sastanak s projekcijama)", None, ""),
}

_ROW = re.compile(
    r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) ([A-Z][a-z]+ \d{1,2}, \d{4})</span>"
    r"(?:(?!</tbody>).)*?(\d{1,2}:\d{2} [ap]m)\s*</td>\s*<td[^>]*>\s*<a href=\"/release\?rid=(\d+)\"",
    re.S,
)


def parse_calendar(html: str, rid: int) -> list[str]:
    """ISO UTC timestamps of the release `rid` found on one FRED calendar page."""
    out = []
    # walk day by day so a time is always paired with the day header above it
    days = re.split(r'<span style="font-weight: bold;">', html)
    for block in days[1:]:
        m = re.match(
            r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) ([A-Z][a-z]+ \d{1,2}, \d{4})", block
        )
        if not m:
            continue
        day = datetime.strptime(m.group(1), "%B %d, %Y")
        for hm, r in re.findall(r"(\d{1,2}:\d{2} [ap]m)\s*</td>\s*<td[^>]*>\s*<a href=\"/release\?rid=(\d+)\"", block):
            if int(r) != rid:
                continue
            t = datetime.strptime(hm, "%I:%M %p")
            local = day.replace(hour=t.hour, minute=t.minute, tzinfo=CT)
            out.append(local.astimezone(UTC).isoformat())
    return sorted(set(out))


def _get(c: httpx.Client, url: str, params: dict) -> httpx.Response:
    """GET with a few polite retries (FRED sometimes drops a connection); never hammers the site."""
    import time

    for attempt in range(4):
        try:
            r = c.get(url, params=params)
            r.raise_for_status()
            return r
        except httpx.HTTPError:
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def fetch(years: list[int], client: httpx.Client | None = None) -> dict:
    c = client or httpx.Client(timeout=90, follow_redirects=True)
    by_rid: dict[int, list[str]] = {}
    for rid in sorted({v[0] for v in RELEASES.values()}):
        ts: list[str] = []
        for y in years:
            r = _get(
                c,
                "https://fred.stlouisfed.org/releases/calendar",
                {"od": "asc", "rid": rid, "view": "year", "vs": f"{y}-01-01", "ve": f"{y}-12-31"},
            )
            ts += parse_calendar(r.text, rid)
        by_rid[rid] = sorted(set(ts))
    events = {
        k: {"label": v[1], "rid": v[0], "series": v[2], "transform": v[3], "times": by_rid[v[0]]}
        for k, v in RELEASES.items()
    }
    return {
        "source": "FRED release calendar (fred.stlouisfed.org/releases/calendar), vrijeme CT → UTC",
        "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "years": years,
        "events": events,
    }


def fetch_series(sid: str, client: httpx.Client | None = None) -> list[tuple[str, float]]:
    """Current-vintage FRED values (revised, not the first print)."""
    c = client or httpx.Client(timeout=90, follow_redirects=True)
    r = _get(c, "https://fred.stlouisfed.org/graph/fredgraph.csv", {"id": sid})
    rows = []
    for line in r.text.splitlines()[1:]:
        d, _, v = line.partition(",")
        if v not in (".", ""):
            rows.append((d, float(v)))
    return rows


def main() -> None:
    years = list(range(2025, datetime.now(UTC).year + 1))
    data = fetch(years)
    c = httpx.Client(timeout=90, follow_redirects=True)
    data["series"] = {}
    for _k, (_rid, _l, sid, _t) in RELEASES.items():
        if sid and sid not in data["series"]:
            data["series"][sid] = fetch_series(sid, c)[-60:]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1))
    for k, e in data["events"].items():
        print(f"{k:10s} rid={e['rid']:4d} {len(e['times']):3d} objava  {e['times'][:1]} … {e['times'][-1:]}")


if __name__ == "__main__":
    main()
