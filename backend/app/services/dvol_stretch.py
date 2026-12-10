"""Round 101: paper tracking of the Connors "VIX stretch" rule on BTC/ETH with Deribit DVOL. Signals + push only.

Rule (unchanged from lab/dvol101.py): long at the daily close (UTC) when close > SMA200 and DVOL closed >= 5 % above
its SMA10 on three days in a row; exit at the first close with RSI(2) > 65. Crypto trades 24/7, so the paper trade
enters at the signal close (as in the backtest). Backtest 2021-04 -> 2026-11: n 74, +1.02 % net per trade, p 0.023.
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

CATEGORY = "DVOL_STRETCH"
URL = "/tocnost"
FORWARD_START = "2026-12-11"
BINANCE = "https://data-api.binance.vision/api/v3"
DERIBIT = "https://www.deribit.com/api/v2/public/get_volatility_index_data"
COINS = {"BTC": "BTCUSDT", "ETH": "ETHUSDT"}
STRETCH, DAYS, EXIT_RSI = 0.05, 3, 65.0
COST = 0.0018
MIN_N = 30
BACKTEST = {"all": 1.02, "BTC": 0.36, "ETH": 1.79}  # % net per trade, round 101
RULE = (
    "Long na dnevnom zatvaranju (UTC) kad je cijena iznad SMA200, a Deribit DVOL (indeks straha) je tri dana zaredom "
    "≥ 5 % iznad svoje SMA10; izlaz na prvom zatvaranju s RSI(2) > 65. Bez stopa (kao u backtestu)."
)


def rsi2(c: pd.Series) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _get(url: str, params: dict[str, Any]) -> Any:
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch(coin: str, now: datetime | None = None, get: Any = None) -> tuple[pd.Series, pd.Series]:
    """Completed UTC daily closes of price (Binance) and DVOL (Deribit, candle timestamp = start of day)."""
    get = get or _get
    today = pd.Timestamp(now or datetime.now(UTC)).tz_convert("UTC").normalize().tz_localize(None)
    rows = get(f"{BINANCE}/klines", {"symbol": COINS[coin], "interval": "1d", "limit": 400})
    px = pd.Series([float(r[4]) for r in rows], index=pd.to_datetime([int(r[0]) for r in rows], unit="ms"))
    end = int(today.timestamp() * 1000)
    start = end - 120 * 86_400_000
    res = get(DERIBIT, {"currency": coin, "start_timestamp": start, "end_timestamp": end, "resolution": "1D"})
    data = res["result"]["data"] if "result" in res else res["data"]
    vol = pd.Series([float(x[4]) for x in data], index=pd.to_datetime([int(x[0]) for x in data], unit="ms"))
    px, vol = px.sort_index(), vol[~vol.index.duplicated()].sort_index()
    return px[px.index < today], vol[vol.index < today]


def track(px: pd.Series, vol: pd.Series, forward_start: str = FORWARD_START) -> dict[str, Any]:
    if len(px) < 205:
        return {"status": "nema podataka", "closed": []}
    v = vol.reindex(px.index)
    stretch = (v / v.rolling(10).mean() - 1 >= STRETCH).astype(float).rolling(DAYS).sum() == DAYS
    r = rsi2(px).to_numpy()
    s200 = px.rolling(200).mean().to_numpy()
    c, t, st = px.to_numpy(), px.index, stretch.to_numpy()
    start = pd.Timestamp(forward_start)
    closed: list[dict[str, Any]] = []
    open_pos: dict[str, Any] | None = None
    for i in range(200, len(c)):
        if open_pos is not None:
            if r[i] > EXIT_RSI:
                closed.append(
                    {
                        **open_pos,
                        "exit_date": str(t[i].date()),
                        "exit": float(c[i]),
                        "net_pct": (c[i] / open_pos["entry"] - 1 - COST) * 100,
                    }
                )
                open_pos = None
            continue
        if t[i] >= start and c[i] > s200[i] and st[i]:
            open_pos = {"entry_date": str(t[i].date()), "entry": float(c[i])}
    last = len(c) - 1
    vl = v.iloc[-1]
    vm = v.rolling(10).mean().iloc[-1]
    return {
        "status": "ok",
        "date": str(t[last].date()),
        "price": float(c[last]),
        "sma200": float(s200[last]),
        "trend_up": bool(c[last] > s200[last]),
        "rsi2": None if math.isnan(r[last]) else float(r[last]),
        "dvol": None if pd.isna(vl) else float(vl),
        "dvol_vs_sma10_pct": None if pd.isna(vl) or pd.isna(vm) or vm == 0 else float((vl / vm - 1) * 100),
        "stretch_days": int((v / v.rolling(10).mean() - 1 >= STRETCH).astype(int).iloc[-DAYS:].sum()),
        "open": open_pos,
        "closed": closed,
    }


def summary(markets: list[dict[str, Any]]) -> dict[str, Any]:
    x = np.array([tr["net_pct"] for m in markets for tr in m.get("closed", [])], float)
    n = len(x)
    out: dict[str, Any] = {"n": n}
    if n:
        out.update(mean_pct=float(x.mean()), win=float((x > 0).mean()), sum_pct=float(x.sum()))
    p = None
    if n >= 2 and x.std(ddof=1) > 0:
        z = x.mean() / (x.std(ddof=1) / math.sqrt(n))
        p = 0.5 * math.erfc(z / math.sqrt(2))
    out["p"] = p
    if n < MIN_N:
        out["state"] = "premalo"
        out["text"] = f"{n}/{MIN_N} zatvorenih tradeova. Do tada je rezultat slučajnost, ne dokaz."
    elif out["mean_pct"] > 0 and p is not None and p < 0.05:
        out["state"] = "prolaz"
        out["text"] = "Forward test potvrđuje backtest (Ø > 0, p < 0,05). I dalje bez automatskih naloga."
    elif out["mean_pct"] <= 0:
        out["state"] = "pad"
        out["text"] = f"Forward Ø ≤ 0 nakon {MIN_N} tradeova: pravilo ne radi uživo."
    else:
        out["state"] = "nejasno"
        out["text"] = "Ø > 0, ali još nije značajno; praćenje se nastavlja."
    return out


def run(now: datetime | None = None, get: Any = None) -> dict[str, Any]:
    markets = []
    for coin in COINS:
        try:
            st = track(*fetch(coin, now, get))
        except (requests.RequestException, KeyError, ValueError) as exc:
            st = {"status": f"nedostupno: {exc}"[:120], "closed": []}
        markets.append({"symbol": coin, "source": "Binance dnevno + Deribit DVOL", **st})
    return {
        "round": 101,
        "rule": RULE,
        "forward_start": FORWARD_START,
        "criteria": f"prolaz: ≥ {MIN_N} tradeova, Ø neto > 0, p < 0,05",
        "backtest_mean_pct": BACKTEST,
        "markets": markets,
        "summary": summary(markets),
        "updated_at": datetime.now(UTC).isoformat(),
    }


def _px(v: float | None) -> str:
    return "—" if v is None else f"{v:,.2f}"


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for m in data.get("markets", []):
        if m.get("status") != "ok":
            continue
        sym = m["symbol"]
        if m.get("open") and m["open"]["entry_date"] == m["date"]:
            out.append(
                (
                    f"dvol:in:{sym}:{m['date']}",
                    f"NEPOTVRĐENO · {sym} DVOL stretch: LONG",
                    f"{sym} zatvorio {m['date']} na {_px(m['price'])} iznad SMA200; DVOL {m['dvol']:.1f} "
                    "tri dana ≥ 5 % "
                    "iznad SMA10 (strah raste). Papirnati ulaz na ovom zatvaranju; izlaz kad RSI(2) > 65. Bez naloga.",
                )
            )
        for tr in m.get("closed", []):
            out.append(
                (
                    f"dvol:close:{sym}:{tr['entry_date']}",
                    f"{sym} DVOL stretch zatvoren: {tr['net_pct']:+.2f} %",
                    f"{_px(tr['entry'])} → {_px(tr['exit'])} ({tr['entry_date']} → {tr['exit_date']}), neto.",
                )
            )
    return out


def _file():  # noqa: ANN202
    return out_dir() / "dvol_stretch.json"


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
            "message": "Radnik još nije pokrenuo praćenje (jednom dnevno nakon 00:00 UTC).",
            "markets": [],
        }
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
