"""Trend module service: refresh free daily data (FRED, Binance), compute TSMOM signals, push on changes."""

from __future__ import annotations

import csv
import io
import json
import os
import time
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

import httpx
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.notifier import notify
from engine import trend as T

RESULTS = Path(__file__).resolve().parents[2] / "lab" / "output" / "trend_results.json"
UA = {"User-Agent": "SmartTrade/0.1 (student project; daily data)"}


def data_dir() -> Path:
    cache = (
        Path(os.environ.get("SMARTTRADE_CACHE_DIR", "")) / "trend" if os.environ.get("SMARTTRADE_CACHE_DIR") else None
    )
    if cache is not None:
        return cache
    return T.RAW


def _read_dir() -> Path:
    """Prefer freshly downloaded data; fall back to the repo's data/raw/trend (or the read-only /data mount)."""
    for d in (data_dir(), T.RAW, Path("/data/raw/trend")):
        if d.exists() and any(d.glob("*.csv")):
            return d
    return data_dir()


def refresh_data(client: httpx.Client | None = None) -> dict:
    out_dir = data_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    c = client or httpx.Client(timeout=60, headers=UA)
    status: dict[str, object] = {}
    for mid in [m for m, (_, cls) in T.MARKETS.items() if cls != "crypto"] + ["DTB3"]:
        try:
            r = c.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": mid})
            r.raise_for_status()
            rows = [
                (d, v) for d, v in csv.reader(io.StringIO(r.text)) if d != "observation_date" and v not in (".", "")
            ]
            with open(out_dir / f"{mid}.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["date", "close"])
                w.writerows(rows)
            status[mid] = len(rows)
        except httpx.HTTPError as exc:
            status[mid] = f"nedostupno: {exc}"[:120]
        time.sleep(0.5)
    for sym in ("BTCUSDT", "ETHUSDT"):
        try:
            klines: list[list] = []
            start = 1500000000000
            while True:
                r = c.get(
                    "https://data-api.binance.vision/api/v3/klines",
                    params={"symbol": sym, "interval": "1d", "limit": 1000, "startTime": start},
                )
                r.raise_for_status()
                part = r.json()
                if not part:
                    break
                klines += part
                start = part[-1][0] + 86400000
                if len(part) < 1000:
                    break
            with open(out_dir / f"{sym}.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["date", "close"])
                for k in klines:
                    w.writerow([datetime.fromtimestamp(k[0] / 1000, UTC).date().isoformat(), k[4]])
            status[sym] = len(klines)
        except httpx.HTTPError as exc:
            status[sym] = f"nedostupno: {exc}"[:120]
    _compute.cache_clear()
    return status


@lru_cache(maxsize=2)
def _compute(dir_str: str, mtime: float) -> dict:
    closes = T.load_closes(Path(dir_str))
    if len(closes) < 5:
        return {"status": "no_data"}
    rets = T.daily_returns(closes)
    res = T.backtest(rets)
    m = res.monthly
    oos = m.loc["2012-01":]
    scale = 0.10 / float(oos.std(ddof=1) * np.sqrt(12))
    curve = (1 + oos * scale).cumprod() * 10000
    as_of = {k: str(v.index[-1].date()) for k, v in closes.items() if k in T.MARKETS}
    return {
        "status": "ok",
        "signals": T.current_signals(rets),
        "as_of": as_of,
        "oos_curve": [{"month": str(k), "value": round(float(v), 2)} for k, v in curve.items()],
        "live_stats": {"in_sample": T.stats(m.loc[:"2011-12"]), "oos": T.stats(oos)},
    }


def view() -> dict:
    d = _read_dir()
    mtime = max((p.stat().st_mtime for p in d.glob("*.csv")), default=0.0)
    data = _compute(str(d), mtime) if mtime else {"status": "no_data"}
    pre = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    return {
        **data,
        "preregistered_results": pre,
        "validated": False,
        "rule": "Svaki mjesec: long ako je tržište u zadnjih 12 mj. poraslo, short ako je palo; veličina "
        "obrnuto proporcionalna volatilnosti (Moskowitz, Ooi & Pedersen 2012).",
        "sources": [
            {"title": "FRED (St. Louis Fed)", "url": "https://fred.stlouisfed.org/"},
            {"title": "Binance market data", "url": "https://data-api.binance.vision/"},
            {"title": "Moskowitz, Ooi, Pedersen (2012)", "url": "https://papers.ssrn.com/abstract=2089463"},
        ],
        "disclaimer": "Informativno, nije financijski savjet.",
    }


def refresh_and_notify(db: Session) -> dict:
    before = {s["market"]: s["direction"] for s in (view().get("signals") or [])}
    status = refresh_data()
    after = view().get("signals") or []
    from app.core.config import get_settings

    users = list(db.scalars(select(User))) if get_settings().trend_push else []
    pushed = 0
    for s in after:
        if before and before.get(s["market"]) not in (None, s["direction"]):
            for u in users:
                r = notify(
                    db,
                    u,
                    "TREND",
                    f"NEPOTVRĐENO · Trend: {s['name']} → {'LONG' if s['direction'] == 'long' else 'SHORT'}",
                    f"Povrat 12 mj. {s['past_12m'] * 100:+.1f} % · udio {abs(s['weight']) * 100:.1f} % kapitala",
                    url="/ulaganja?tab=trend",
                    dedup_key=f"trend:{s['market']}:{s['decided_at']}:{s['direction']}",
                )
                pushed += r == "sent"
    return {"refreshed": status, "pushed": pushed}
