"""Earnings analyst: latest quarter facts from SEC EDGAR XBRL (companyfacts), no estimates.

SEC asks every client for a User-Agent with a name and contact (SEC_USER_AGENT in .env) and at most 10 requests per
second; without it this module does nothing ("nema podataka"). Results are cached for 24 h.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx

from app.core import state
from app.core.config import get_settings
from app.services.providers.base import ProviderUnavailable, Throttle

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
REVENUE = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet")
_throttle = Throttle(0.15)


def _client() -> httpx.Client:
    ua = get_settings().sec_user_agent
    if not ua:
        raise ProviderUnavailable("SEC_USER_AGENT nije postavljen")
    return httpx.Client(timeout=15, headers={"User-Agent": ua, "Accept-Encoding": "gzip"})


def cik_for(ticker: str, client: httpx.Client | None = None) -> int | None:
    m = state.get("sec_tickers")
    if not m:
        c = client or _client()
        _throttle.wait()
        try:
            r = c.get(TICKERS_URL)
            r.raise_for_status()
            m = {v["ticker"].upper(): int(v["cik_str"]) for v in r.json().values()}
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            raise ProviderUnavailable(f"sec: {exc}") from exc
        state.put("sec_tickers", m)
    return m.get(ticker.upper())


def _quarters(facts: dict, concept: str, unit: str = "USD") -> dict[str, dict]:
    """Quarterly values keyed by calendar frame (e.g. CY2025Q3); duration facts only."""
    node = facts.get("facts", {}).get("us-gaap", {}).get(concept, {}).get("units", {}).get(unit, [])
    out: dict[str, dict] = {}
    for f in node:
        fr = f.get("frame", "")
        if fr.startswith("CY") and "Q" in fr and not fr.endswith("I"):
            out[fr] = f
    return out


def _instant(facts: dict, concept: str) -> dict | None:
    node = facts.get("facts", {}).get("us-gaap", {}).get(concept, {}).get("units", {}).get("USD", [])
    inst = [f for f in node if f.get("frame", "").endswith("I")]
    return max(inst, key=lambda f: f["end"]) if inst else None


def summarize_facts(facts: dict) -> dict:
    """Latest quarter revenue, net income, diluted EPS, YoY growth, net margin and debt/equity."""
    rev: dict[str, dict] = {}
    for c in REVENUE:
        rev = _quarters(facts, c)
        if rev:
            break
    ni = _quarters(facts, "NetIncomeLoss")
    eps = _quarters(facts, "EarningsPerShareDiluted", "USD/shares")
    if not rev:
        return {"status": "no_data"}
    last = max(rev, key=lambda k: (int(k[2:6]), int(k[-1])))
    prev_year = f"CY{int(last[2:6]) - 1}{last[6:]}"
    r_now = rev[last]["val"]
    r_prev = rev.get(prev_year, {}).get("val")
    n_now = ni.get(last, {}).get("val")
    debt = _instant(facts, "LongTermDebtNoncurrent") or _instant(facts, "LongTermDebt")
    eq = _instant(facts, "StockholdersEquity")
    out = {
        "status": "ok",
        "quarter": last,
        "period_end": rev[last].get("end"),
        "filed": rev[last].get("filed"),
        "form": rev[last].get("form"),
        "revenue": r_now,
        "revenue_yoy": (r_now / r_prev - 1) if r_prev else None,
        "net_income": n_now,
        "net_margin": (n_now / r_now) if n_now is not None and r_now else None,
        "eps_diluted": eps.get(last, {}).get("val"),
        "eps_yoy": None,
        "debt_to_equity": (debt["val"] / eq["val"]) if debt and eq and eq["val"] > 0 else None,
    }
    e_prev = eps.get(prev_year, {}).get("val")
    if out["eps_diluted"] is not None and e_prev:
        out["eps_yoy"] = out["eps_diluted"] / e_prev - 1 if e_prev > 0 else None
    return out


def score(s: dict) -> tuple[float | None, list[str]]:
    """-2..+2 from growth, margin and leverage; reasons in Croatian with the quarter."""
    if s.get("status") != "ok":
        return None, []
    pts, why = 0, []
    g, m, de = s.get("revenue_yoy"), s.get("net_margin"), s.get("debt_to_equity")
    q = s["quarter"]
    if g is not None:
        pts += 1 if g > 0.10 else -1 if g < 0 else 0
        why.append(f"SEC {q}: prihod {g * 100:+.1f} % na godišnjoj razini")
    if m is not None:
        pts += 1 if m > 0.15 else -1 if m < 0 else 0
        why.append(f"SEC {q}: neto marža {m * 100:.1f} %")
    if de is not None:
        pts += -1 if de > 2 else 0
        why.append(f"SEC: dug/kapital {de:.2f}")
    if s.get("eps_yoy") is not None:
        why.append(f"SEC {q}: EPS {s['eps_diluted']:.2f} ({s['eps_yoy'] * 100:+.0f} % g/g)")
    return float(max(-2, min(2, pts))), why


def facts_for(ticker: str, fetch: bool = True, client: httpx.Client | None = None) -> dict:
    key = f"sec_facts:{ticker.upper()}"
    cached = state.get(key)
    if cached and datetime.fromisoformat(cached["at"]) > datetime.now(UTC) - timedelta(hours=24):
        return cached
    if not fetch:
        return cached or {"status": "no_data", "message": "SEC podaci još nisu pročitani"}
    try:
        c = client or _client()
        cik = cik_for(ticker, c)
        if cik is None:
            out: dict = {"status": "no_data", "message": "nije tvrtka u SEC-u (ETF, kripto, valuta)"}
        else:
            _throttle.wait()
            r = c.get(FACTS_URL.format(cik=cik))
            r.raise_for_status()
            out = summarize_facts(r.json())
            out["cik"] = cik
            out["url"] = f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=10-Q"
    except ProviderUnavailable as exc:
        out = {"status": "no_data", "message": str(exc)}
    except (httpx.HTTPError, ValueError) as exc:
        out = {"status": "error", "message": str(exc)[:160]}
    out["at"] = datetime.now(UTC).isoformat()
    state.put(key, out)
    return out
