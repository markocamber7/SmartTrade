"""Round 59 (passed backtest): crypto funding carry on Deribit — signals + paper tracking, never orders.

Rule B, fixed before the backtest: at the start of each UTC day open the carry (hold BTC/ETH spot and short the
same USD value of the Deribit perpetual) when the mean daily funding of the last 7 complete days × 365 is above
10 %; close it when the mean of the last 3 days is below 0. Paper P&L = funding received + basis change − costs.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

log = logging.getLogger(__name__)
API = "https://www.deribit.com/api/v2/public/"
INSTR = {"BTC": "BTC-PERPETUAL", "ETH": "ETH-PERPETUAL"}
ENTER_APY, EXIT_APY = 0.10, 0.0
COST_SIDE = 0.001 + 0.0005  # spot taker + perpetual taker, per open or close
CATEGORY = "CARRY"
URL = "/carry"
REPORT = Path(__file__).resolve().parents[2] / "lab" / "output" / "carry59" / "report.json"
DISCLAIMER = (
    "Informativno, nije financijski savjet. Prošlo backtest (krug 59), papirnato u tijeku. Rizik burze "
    "(npr. FTX 2022) nije u backtestu; premija je 2025.–2026. pala ispod nerizične kamate."
)


def _file() -> Path:
    return out_dir() / "funding_carry.json"


def _get(method: str, params: dict[str, Any]) -> Any:
    r = requests.get(API + method, params=params, timeout=30)
    r.raise_for_status()
    time.sleep(1.0)  # ≤ 1 request per second
    return r.json()["result"]


def fetch(instr: str, now: datetime, get: Any = None) -> pd.DataFrame:
    """Hourly funding (interest_1h) and index price for the last 10 days."""
    get = get or _get
    end = int(now.timestamp() * 1000)
    rows = get(
        "get_funding_rate_history",
        {"instrument_name": instr, "start_timestamp": end - 10 * 86_400_000, "end_timestamp": end},
    )
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df.index = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
    return df[["interest_1h", "index_price"]].sort_index()


def ticker(instr: str, get: Any = None) -> dict[str, float]:
    t = (get or _get)("ticker", {"instrument_name": instr})
    return {"mark": float(t["mark_price"]), "index": float(t["index_price"])}


def apys(df: pd.DataFrame, today: pd.Timestamp) -> tuple[float | None, float | None]:
    """Annualised mean daily funding of the last 7 and 3 COMPLETE UTC days before `today`."""
    daily = df["interest_1h"].resample("1D").sum()
    daily = daily[daily.index < today]
    if len(daily) < 7:
        return None, None
    return float(daily.iloc[-7:].mean() * 365), float(daily.iloc[-3:].mean() * 365)


def _load() -> dict[str, Any]:
    f = _file()
    if f.exists():
        return json.loads(f.read_text())
    return {"since": None, "coins": {}, "closed": []}


def step(state: dict[str, Any], coin: str, df: pd.DataFrame, tick: dict[str, float], now: datetime) -> list[tuple]:
    """Advance one coin by one daily run. Returns push messages (key, title, body)."""
    today = pd.Timestamp(now).tz_convert("UTC").floor("1D")
    a7, a3 = apys(df, today)
    c = state["coins"].setdefault(coin, {"on": False})
    c.update(apy7=a7, apy3=a3, index=tick["index"], mark=tick["mark"], checked=now.isoformat())
    msgs: list[tuple] = []
    if c["on"]:
        last = pd.Timestamp(c["accrued_to"])
        new = df[df.index > last]["interest_1h"]
        c["funding"] = float(c.get("funding", 0.0) + new.sum())
        if len(new):
            c["accrued_to"] = new.index[-1].isoformat()
        spot = tick["index"] / c["entry_index"] - 1
        perp = -(tick["mark"] / c["entry_mark"] - 1)
        c["pnl"] = c["funding"] + spot + perp - COST_SIDE
        if a3 is not None and a3 < EXIT_APY:
            pnl = c["pnl"] - COST_SIDE
            days = (now - datetime.fromisoformat(c["opened"])).total_seconds() / 86400
            state["closed"].append(
                {
                    "coin": coin,
                    "opened": c["opened"],
                    "closed": now.isoformat(),
                    "days": round(days, 1),
                    "pnl": pnl,
                    "funding": c["funding"],
                }
            )
            msgs.append(
                (
                    f"carry:{coin}:close:{today.date()}",
                    f"Carry {coin}: ZATVORI",
                    f"Funding zadnja 3 dana {a3 * 100:.1f} % godišnje (< 0). Prodaj {coin} spot i zatvori short "
                    f"{INSTR[coin]}. Papirnato: {pnl * 100:+.2f} % za {days:.0f} dana.",
                )
            )
            state["coins"][coin] = {k: c[k] for k in ("apy7", "apy3", "index", "mark", "checked")} | {"on": False}
    elif a7 is not None and a7 > ENTER_APY:
        c.update(
            on=True,
            opened=now.isoformat(),
            entry_index=tick["index"],
            entry_mark=tick["mark"],
            funding=0.0,
            accrued_to=today.isoformat(),
            pnl=-COST_SIDE,
        )
        msgs.append(
            (
                f"carry:{coin}:open:{today.date()}",
                f"Carry {coin}: OTVORI",
                f"Funding zadnjih 7 dana {a7 * 100:.1f} % godišnje (> 10 %). Kupi {coin} spot i otvori short "
                f"{INSTR[coin]} iste USD vrijednosti (delta-neutralno). Zarada = funding, ne smjer cijene.",
            )
        )
    return msgs


def run(now: datetime | None = None, get: Any = None) -> tuple[dict[str, Any], list[tuple]]:
    now = now or datetime.now(UTC)
    state = _load()
    state["since"] = state["since"] or now.isoformat()
    msgs: list[tuple] = []
    for coin, instr in INSTR.items():
        try:
            df = fetch(instr, now, get)
            tick = ticker(instr, get)
        except (requests.RequestException, KeyError, ValueError) as e:
            log.warning("carry %s: %s", coin, e)
            continue
        if df.empty:
            continue
        msgs += step(state, coin, df, tick, now)
    state["updated_at"] = now.isoformat()
    _file().write_text(json.dumps(state, indent=2))
    return state, msgs


def run_and_notify(db: Session) -> dict[str, Any]:
    state, msgs = run()
    sent = 0
    for key, title, body in msgs:
        for u in db.scalars(select(User)):
            sent += notify(db, u, CATEGORY, title, f"{body} {DISCLAIMER}", url=URL, dedup_key=key) == "sent"
    return {"open": [c for c, v in state["coins"].items() if v.get("on")], "closed": len(state["closed"]), "sent": sent}


def view() -> dict[str, Any]:
    state = _load()
    closed = state.get("closed", [])
    paper = {"n": len(closed), "sum_pct": round(sum(t["pnl"] for t in closed) * 100, 2) if closed else None}
    report = json.loads(REPORT.read_text()) if REPORT.exists() else None
    bt = None
    if report:
        bt = {
            k: {
                kk: report[k].get(kk)
                for kk in (
                    "annual_pct",
                    "mean_month_pct",
                    "p",
                    "worst_month_pct",
                    "years_positive",
                    "years_pct",
                    "pass",
                    "time_in_market_pct",
                )
            }
            for k in ("B/pooled", "B/BTC-PERPETUAL", "B/ETH-PERPETUAL", "A/pooled")
            if k in report
        }
    return {
        "state": state,
        "paper": paper,
        "backtest": bt,
        "rules": "Na početku svakog UTC dana: ako je prosječni funding zadnjih 7 dana > 10 % godišnje → OTVORI "
        "(kupi coin spot + short perpetual iste USD vrijednosti na Deribitu). Ako je prosjek zadnja 3 dana < 0 → "
        "ZATVORI. Zarada je funding koji plaćaju long trgovci, a ne smjer cijene (delta-neutralno). Troškovi u "
        "testu: 0,15 % po otvaranju i po zatvaranju.",
        "source": "Deribit javni API (funding po satu), krug 59 u docs/EXPERIMENTS.md",
        "disclaimer": DISCLAIMER,
    }
