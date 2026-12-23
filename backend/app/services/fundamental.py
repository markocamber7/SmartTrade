"""Fundamentalna analiza: price reaction to US macro releases (lab report + continuous live updates).

- lab report: lab/output/fundamental_events.json (EURUSD/GBPUSD M1 2025, PAXG M5 2025-26), python -m lab.fundamental
- live: after every release in the calendar the worker measures the reaction on PAXG (gold) and BTC from public
  Binance 1-minute klines with the same pre-registered windows, and keeps a running log (state "fa_live")
- forecasts: the user can upload a CSV `date,actual,forecast` (e.g. CPI m/m consensus); the surprise model then uses
  the real surprise instead of the PROXY (no consensus data is invented or scraped)
"""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pandas as pd

from app.core import state
from engine import events as E

LAB_OUT = Path(__file__).resolve().parents[2] / "lab" / "output"
REPO = Path(__file__).resolve().parents[3]
DATES = [
    LAB_OUT / "release_dates.json",
    REPO / "data" / "fundamental" / "release_dates.json",
    Path("/data/fundamental/release_dates.json"),
]
LIVE_KEY = "fa_live"
FORECAST_KEY = "fa_forecasts"
LIVE_SYMBOLS = {"PAXGUSDT": "Zlato (PAXG)", "BTCUSDT": "Bitcoin"}
DISCLAIMER = "Informativno, nije financijski savjet."


def release_dates() -> dict | None:
    for p in DATES:
        if p.exists():
            return json.loads(p.read_text())
    return None


def refresh_dates() -> dict:
    """Re-read the FRED calendar (worker, weekly). Written next to the lab output because /data is read-only."""
    from lab.fundamental_data import RELEASES, fetch

    now = datetime.now(UTC)
    data = fetch(list(range(2025, now.year + 2)))
    old = release_dates() or {}
    data["series"] = old.get("series", {})
    (LAB_OUT / "release_dates.json").write_text(json.dumps(data, indent=1))
    return {"events": {k: len(v["times"]) for k, v in data["events"].items()}, "releases": len(RELEASES)}


def report() -> dict:
    p = LAB_OUT / "fundamental_events.json"
    rep: dict[str, Any] = (
        json.loads(p.read_text()) if p.exists() else {"instruments": {}, "error": "Lab još nije pokrenut"}
    )
    dates = release_dates()
    now = pd.Timestamp.now(tz="UTC")
    if dates:
        grouped = E.group_events({k: v["times"] for k, v in dates["events"].items()})
        rep["upcoming"] = [{"t0": t.isoformat(), "kind": k, "all": ks} for t, k, ks in grouped if t > now][:12]
        rep["labels"] = {k: v["label"] for k, v in dates["events"].items()}
    rep["live"] = state.get(LIVE_KEY, [])
    rep["forecasts"] = forecast_model(rep)
    rep["disclaimer"] = DISCLAIMER
    insts: dict = rep.get("instruments", {})
    for inst in insts.values():  # the screen only needs the latest events
        inst["events"] = inst.get("events", [])[-60:]
    return rep


# ------------------------------------------------------------------ live
def _klines_1m(symbol: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    with httpx.Client(timeout=20) as c:
        r = c.get(
            "https://data-api.binance.vision/api/v3/klines",
            params={
                "symbol": symbol,
                "interval": "1m",
                "startTime": int(start.timestamp() * 1000),
                "endTime": int(end.timestamp() * 1000),
                "limit": 200,
            },
        )
        r.raise_for_status()
    rows = r.json()
    idx = pd.to_datetime([int(k[0]) for k in rows], unit="ms", utc=True)
    return pd.DataFrame(
        {
            "open": [float(k[1]) for k in rows],
            "high": [float(k[2]) for k in rows],
            "low": [float(k[3]) for k in rows],
            "close": [float(k[4]) for k in rows],
        },
        index=idx,
    )


def live_update(days: int = 14) -> dict:
    """Measure every release of the last `days` days that ended >= 65 minutes ago and is not in the log yet."""
    dates = release_dates()
    if not dates:
        return {"added": 0, "error": "nema kalendara objava"}
    log: list[dict] = state.get(LIVE_KEY, []) or []
    done = {(e["t0"], e["symbol"]) for e in log}
    now = pd.Timestamp.now(tz="UTC")
    added = 0
    for t0, kind, kinds in E.group_events({k: v["times"] for k, v in dates["events"].items()}):
        if not (now - pd.Timedelta(days=days) <= t0 <= now - pd.Timedelta(minutes=65)):
            continue
        for sym, label in LIVE_SYMBOLS.items():
            if (t0.isoformat(), sym) in done:
                continue
            try:
                df = _klines_1m(sym, t0 - pd.Timedelta(minutes=40), t0 + pd.Timedelta(minutes=65))
            except httpx.HTTPError:
                continue
            r = E.analyse_event(df, t0, kind, 1)
            if r is None:
                continue
            log.append({**r.as_dict(), "t0": t0.isoformat(), "symbol": sym, "label": label, "all": kinds})
            added += 1
    log = sorted(log, key=lambda e: e["t0"])[-300:]
    state.put(LIVE_KEY, log)
    return {"added": added, "total": len(log)}


# ------------------------------------------------------------------ user forecasts
def parse_forecasts(text: str) -> list[dict]:
    """CSV with header date,actual,forecast[,event]; date = release date (YYYY-MM-DD). Numbers with , or ."""
    rows = []
    rd = csv.DictReader(io.StringIO(text.strip()))
    for row in rd:
        row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        try:
            d = pd.Timestamp(row["date"]).strftime("%Y-%m-%d")
            a = float(row["actual"].replace(",", "."))
            f = float(row["forecast"].replace(",", "."))
        except (KeyError, ValueError):
            continue
        rows.append({"date": d, "actual": a, "forecast": f, "event": row.get("event") or "cpi"})
    return rows


def save_forecasts(rows: list[dict]) -> int:
    cur = {(r["date"], r["event"]): r for r in state.get(FORECAST_KEY, []) or []}
    for r in rows:
        cur[(r["date"], r["event"])] = r
    state.put(FORECAST_KEY, sorted(cur.values(), key=lambda r: r["date"]))
    return len(cur)


def forecast_model(rep: dict) -> dict:
    """Model 1 with the user's real surprises: S = A - F, Z with expanding std (min 12, shift 1)."""
    rows = state.get(FORECAST_KEY, []) or []
    if not rows:
        return {
            "n": 0,
            "note": "Nema unesenih prognoza. Učitaj CSV (datum, stvarno, prognoza) da model koristi pravo "
            "iznenađenje umjesto PROXY-ja.",
        }
    s = pd.Series({(r["date"], r["event"]): r["actual"] - r["forecast"] for r in rows})
    sd = s.expanding(min_periods=12).std().shift(1)
    z = (s / sd).to_dict()
    models: dict[str, dict] = {}
    out: dict = {"n": len(rows), "models": models}
    events = [
        *[(sym, e) for sym, inst in rep.get("instruments", {}).items() for e in inst.get("events", [])],
        *[(e["symbol"], e) for e in rep.get("live", [])],
    ]
    for sym in {s_ for s_, _ in events}:
        pts = []
        for s_, e in events:
            if s_ != sym or e["car"].get("30") is None:
                continue
            key = (e["t0"][:10], e["kind"])
            zz = z.get(key)
            if zz is not None and np.isfinite(zz):
                pts.append((float(zz), float(e["car"]["30"])))
        models[sym] = E.surprise_model(pts)
    return out


# ------------------------------------------------------------------ worker jobs (take a db session like all jobs)
def job_live(_db: object = None) -> dict:
    """Every 15 min: measure releases that just happened (continuous analysis)."""
    return live_update()


def job_weekly(_db: object = None) -> dict:
    """Sunday: refresh the FRED calendar and re-run the lab event study on the historical data that exists here."""
    out: dict = {}
    try:
        out["dates"] = refresh_dates()
    except Exception as exc:  # noqa: BLE001 - network problems must not kill the job
        out["dates_error"] = str(exc)[:160]
    try:
        from lab import fundamental as LF

        rep = LF.run()
        (LAB_OUT / "fundamental_events.json").write_text(json.dumps(rep, ensure_ascii=False))
        out["instruments"] = list(rep["instruments"])
    except Exception as exc:  # noqa: BLE001
        out["lab_error"] = str(exc)[:160]
    return out
