"""Round 81: paper tracking of Connors RSI(2) on NASDAQ-100 and S&P 500 (daily, FRED closes). Signals + push only.

Rule (unchanged from lab/rsi81.py): long when close > SMA200 and RSI(2) < 10; exit on the first close above SMA5.
Live timing: FRED publishes a close the next day, so the paper trade enters on the close AFTER the signal close and
exits on the close after the exit signal.
This code on NDX 2009-26: +0.43 % net per trade (n 159); SPX 2017-26: +0.19 % (n 79).
"""

from __future__ import annotations

import csv
import io
import json
import math
from datetime import UTC, datetime
from typing import Any

import httpx
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify
from app.services.trend import UA

CATEGORY = "RSI2_INDEX"
URL = "/tocnost"
FORWARD_START = "2026-12-10"
MARKETS = {"US100": ("NASDAQ100", "Nasdaq 100"), "US500": ("SP500", "S&P 500")}
THRESHOLD = 10.0
COST, SWAP_NIGHT = 0.0003, 0.0002
MIN_N = 30
BACKTEST = {"US100": 0.428, "US500": 0.186}  # % net per trade with the live (lagged) timing
RULE = (
    "Connors RSI(2): long kad je zatvaranje iznad SMA200 i RSI(2) < 10; izlaz na prvom zatvaranju iznad SMA5. "
    "Ulaz i izlaz na zatvaranju dan nakon signala (FRED objavljuje zatvaranje sljedeći dan). Bez stopa."
)


def fetch(series_id: str, client: httpx.Client | None = None) -> pd.Series:
    c = client or httpx.Client(timeout=60, headers=UA)
    r = c.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": series_id, "cosd": "2023-01-01"})
    r.raise_for_status()
    rows = [(d, v) for d, v in csv.reader(io.StringIO(r.text)) if d != "observation_date" and v not in (".", "")]
    s = pd.Series([float(v) for _, v in rows], index=pd.to_datetime([d for d, _ in rows]))
    return s.sort_index()


def rsi2(c: pd.Series) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def track(c: pd.Series, forward_start: str = FORWARD_START) -> dict[str, Any]:
    """State machine over closes; trades count only if the signal close is on/after forward_start."""
    c = c.dropna()
    if len(c) < 205:
        return {"status": "nema podataka", "closed": []}
    r = rsi2(c).to_numpy()
    s200 = c.rolling(200).mean().to_numpy()
    s5 = c.rolling(5).mean().to_numpy()
    px, t = c.to_numpy(), c.index
    start = pd.Timestamp(forward_start)
    closed: list[dict[str, Any]] = []
    open_pos: dict[str, Any] | None = None
    pending_entry: dict[str, Any] | None = None
    pending_exit = False
    for i in range(200, len(px)):
        if pending_entry is not None:  # enter on this close
            open_pos = {"signal_date": pending_entry["signal_date"], "entry_date": str(t[i].date()), "entry": px[i]}
            pending_entry = None
            continue
        if open_pos is not None:
            if pending_exit:
                nights = (t[i] - pd.Timestamp(open_pos["entry_date"])).days
                gross = px[i] / open_pos["entry"] - 1
                closed.append(
                    {
                        **open_pos,
                        "exit_date": str(t[i].date()),
                        "exit": px[i],
                        "net_pct": (gross - COST - SWAP_NIGHT * nights) * 100,
                    }
                )
                open_pos, pending_exit = None, False
            elif px[i] > s5[i]:
                pending_exit = True
            continue
        if t[i] >= start and px[i] > s200[i] and r[i] < THRESHOLD:
            pending_entry = {"signal_date": str(t[i].date())}
    last = len(px) - 1
    return {
        "status": "ok",
        "date": str(t[last].date()),
        "price": float(px[last]),
        "rsi2": float(r[last]) if not math.isnan(r[last]) else None,
        "sma200": float(s200[last]),
        "sma5": float(s5[last]),
        "trend_up": bool(px[last] > s200[last]),
        "pending_entry": pending_entry,
        "open": open_pos,
        "exit_signal": pending_exit,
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
        out["text"] = "Forward Ø ≤ 0 nakon 30 tradeova: pravilo ne radi uživo."
    else:
        out["state"] = "nejasno"
        out["text"] = "Ø > 0, ali još nije značajno; praćenje se nastavlja."
    return out


def run(client: httpx.Client | None = None) -> dict[str, Any]:
    markets = []
    for sym, (sid, name) in MARKETS.items():
        try:
            st = track(fetch(sid, client))
        except (httpx.HTTPError, ValueError) as exc:
            st = {"status": f"nedostupno: {exc}"[:120], "closed": []}
        markets.append({"symbol": sym, "name": name, "source": f"FRED {sid}", **st})
    return {
        "round": 81,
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
        if m.get("pending_entry"):
            d = m["pending_entry"]["signal_date"]
            out.append(
                (
                    f"rsi2:in:{sym}:{d}",
                    f"NEPOTVRĐENO · {sym} RSI(2): LONG",
                    f"{m['name']} zatvorio {d} na {_px(m['price'])}, RSI(2) {m['rsi2']:.1f} < 10, iznad SMA200. "
                    "Papirnati ulaz na današnjem zatvaranju; izlaz kad zatvaranje prijeđe SMA5. Bez naloga.",
                )
            )
        if m.get("open") and m.get("exit_signal"):
            out.append(
                (
                    f"rsi2:exit:{sym}:{m['open']['entry_date']}",
                    f"{sym} RSI(2): signal za izlaz",
                    f"Zatvaranje {m['date']} ({_px(m['price'])}) iznad SMA5 ({_px(m['sma5'])}). "
                    "Papirnati izlaz na današnjem zatvaranju.",
                )
            )
        for tr in m.get("closed", []):
            out.append(
                (
                    f"rsi2:close:{sym}:{tr['entry_date']}",
                    f"{sym} RSI(2) zatvoren: {tr['net_pct']:+.2f} %",
                    f"{_px(tr['entry'])} → {_px(tr['exit'])} ({tr['entry_date']} → {tr['exit_date']}), neto.",
                )
            )
    return out


def _file():  # noqa: ANN202
    return out_dir() / "rsi2_index.json"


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
        return {"status": "čeka", "message": "Radnik još nije pokrenuo praćenje (dvaput dnevno).", "markets": []}
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = "Informativno, nije financijski savjet."
    return data
