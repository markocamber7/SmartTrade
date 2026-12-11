"""Round 119 M1: paper tracking of weekly time-series momentum on BTC/ETH (Liu & Tsyvinski 2021). Signals + push only.

Rule (unchanged from lab/tsmom119.py): at each Sunday close (UTC), if the coin's last-7-day return is > 0, hold it the
next week, otherwise stay in cash. Cost 0.18 % per change of position. Backtest 2019-01 → 2026-11 (only after the
paper's sample): BTC+ETH 413 weeks, +0.81 % net per week, p 0.005, halves +1.20 / +0.43 %, 6 of 8 years positive,
Sharpe 0.92 vs 0.88 buy-and-hold, just above the 95th percentile of random exposure (0.77 %). NEPOTVRĐENO.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

CATEGORY = "TSMOM_WEEKLY"
URL = "/tocnost"
FORWARD_START = "2026-12-13"  # first Sunday close after pre-registration: the first held week is 12-14 → 12-20
BINANCE = "https://data-api.binance.vision/api/v3/klines"
COINS = {"BTC": "BTCUSDT", "ETH": "ETHUSDT"}
COST = 0.0018
MIN_WEEKS = 52
BACKTEST = {"mean_week_pct": 0.81, "exposure": 0.52}
RULE = (
    "Svake nedjelje na zatvaranju dnevne svijeće (00:00 UTC ponedjeljak): ako je coin u zadnjih 7 dana rastao, drži ga "
    "idući tjedan; ako nije, gotovina. Samo long, bez poluge. Trošak 0,18 % po promjeni pozicije."
)


def weekly(daily: pd.DataFrame) -> pd.Series:
    """Sunday closes from closed daily candles; the last bin is kept only if its Sunday candle is in the data."""
    c = daily["close"]
    w = c.resample("W-SUN").last().dropna()
    last_day = c.index[-1]
    return w[w.index <= last_day.normalize()]


def track(daily: pd.DataFrame, forward_start: str = FORWARD_START) -> dict[str, Any]:
    if len(daily) < 30:
        return {"status": "nema podataka", "weeks": []}
    w = weekly(daily)
    r = w.pct_change()
    pos = (r > 0).astype(float)
    start = pd.Timestamp(forward_start)
    weeks: list[dict[str, Any]] = []
    prev = 0.0
    for i in range(1, len(w)):
        t = w.index[i]
        held = float(pos.iloc[i - 1]) if i >= 1 and not math.isnan(r.iloc[i - 1]) else 0.0
        if w.index[i - 1] < start:
            prev = held
            continue
        net = held * float(r.iloc[i]) - COST * abs(held - prev)
        weeks.append(
            {"week_end": str(t.date()), "held": int(held), "ret_pct": float(r.iloc[i]) * 100, "net_pct": net * 100}
        )
        prev = held
    last = len(w) - 1
    return {
        "status": "ok",
        "week_end": str(w.index[last].date()),
        "close": float(w.iloc[last]),
        "ret7_pct": float(r.iloc[last]) * 100 if not math.isnan(r.iloc[last]) else None,
        "signal": "DRŽI" if r.iloc[last] > 0 else "GOTOVINA",
        "price": float(daily["close"].iloc[-1]),
        "weeks": weeks,
    }


def fetch(sym: str, now: datetime | None = None, get: Any = None) -> pd.DataFrame:
    """Last 120 *closed* daily candles (the still-forming day is dropped)."""
    get = get or (lambda url, params: requests.get(url, params=params, timeout=30).json())
    k = get(BINANCE, {"symbol": sym, "interval": "1d", "limit": 120})
    df = pd.DataFrame([[x[0], *map(float, x[1:5])] for x in k], columns=["t", "open", "high", "low", "close"])
    df.index = pd.to_datetime(df.pop("t"), unit="ms")
    now_ts = pd.Timestamp(now or datetime.now(UTC))
    now_ts = now_ts.tz_convert("UTC").tz_localize(None) if now_ts.tzinfo else now_ts
    return df[df.index + pd.Timedelta(days=1) <= now_ts]


def summary(markets: list[dict[str, Any]]) -> dict[str, Any]:
    by_week: dict[str, list[float]] = {}
    for m in markets:
        for wk in m.get("weeks", []):
            by_week.setdefault(wk["week_end"], []).append(wk["net_pct"])
    x = np.array([np.mean(v) for _, v in sorted(by_week.items())], float)
    n = len(x)
    out: dict[str, Any] = {"n": n}
    if n:
        out.update(mean_pct=float(x.mean()), sum_pct=float(x.sum()), win=float((x > 0).mean()))
    p = None
    if n >= 2 and x.std(ddof=1) > 0:
        z = x.mean() / (x.std(ddof=1) / math.sqrt(n))
        p = 0.5 * math.erfc(z / math.sqrt(2))
    out["p"] = p
    if n < MIN_WEEKS:
        out["state"] = "premalo"
        out["text"] = f"{n}/{MIN_WEEKS} tjedana. Do tada je rezultat slučajnost, ne dokaz."
    elif out["mean_pct"] > 0 and p is not None and p < 0.05:
        out["state"] = "prolaz"
        out["text"] = "Forward test potvrđuje backtest (Ø > 0, p < 0,05). I dalje bez automatskih naloga."
    elif out["mean_pct"] <= 0:
        out["state"] = "pad"
        out["text"] = f"Forward Ø ≤ 0 nakon {MIN_WEEKS} tjedana: pravilo ne radi uživo."
    else:
        out["state"] = "nejasno"
        out["text"] = "Ø > 0, ali još nije značajno; praćenje se nastavlja."
    return out


def run(now: datetime | None = None, get: Any = None) -> dict[str, Any]:
    markets = []
    for coin, sym in COINS.items():
        try:
            st = track(fetch(sym, now, get))
        except (requests.RequestException, KeyError, ValueError, TypeError) as exc:
            st = {"status": f"nedostupno: {exc}"[:120], "weeks": []}
        markets.append({"symbol": coin, "source": "Binance 1d", **st})
    return {
        "round": 119,
        "rule": RULE,
        "forward_start": FORWARD_START,
        "criteria": f"prolaz: ≥ {MIN_WEEKS} tjedana, Ø neto tjedno > 0, p < 0,05",
        "backtest": BACKTEST,
        "markets": markets,
        "summary": summary(markets),
        "updated_at": datetime.now(UTC).isoformat(),
    }


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for m in data.get("markets", []):
        if m.get("status") != "ok" or m.get("ret7_pct") is None:
            continue
        sym, we = m["symbol"], m["week_end"]
        if we < FORWARD_START:
            continue
        hold = m["signal"] == "DRŽI"
        out.append(
            (
                f"tsmom:{sym}:{we}",
                f"NEPOTVRĐENO · {sym} tjedni momentum: {'DRŽI idući tjedan' if hold else 'GOTOVINA idući tjedan'}",
                f"{sym} tjedan do {we}: {m['ret7_pct']:+.1f} % (zatvaranje {m['close']:,.0f}). "
                f"{'Povrat > 0 → long do iduće nedjelje.' if hold else 'Povrat ≤ 0 → bez pozicije do iduće nedjelje.'} "
                "Papirnato, bez naloga.",
            )
        )
    return out


def _file():  # noqa: ANN202
    return out_dir() / "tsmom_weekly.json"


def run_and_notify(db: Session) -> dict:
    data = run()
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, indent=1, default=str))
    msgs = messages(data)
    sent = 0
    for u in db.scalars(select(User)):
        for key, title, body in msgs:
            sent += notify(db, u, CATEGORY, title, body, url=URL, dedup_key=key) == "sent"
    return {"markets": len(data["markets"]), "messages": len(msgs), "sent": sent, "n": data["summary"]["n"]}


def view() -> dict:
    f = _file()
    if not f.exists():
        return {
            "status": "čeka",
            "message": "Radnik još nije pokrenuo praćenje (svaki dan u 00:07 UTC).",
            "markets": [],
        }
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
