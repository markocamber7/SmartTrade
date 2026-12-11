"""Round 45: paper signals of the reproduced Donchian trend rules (Tttiiimmm-code/trading-bot) on 10 crypto markets.

Every 4 h after the H4 close: rebuild each market from Binance public candles with the same code as the backtest
(lab.donchian_ref), list the waiting signal / open position with its current trailing stop, and count trades whose
signal came after paper tracking started. Push for new signals and closed trades. Never places orders.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify
from lab import donchian_ref as D

CATEGORY = "DONCHIAN"
URL = "/donchian"
RISK_PCT = 0.5  # the reference's portfolio risk per trade
ACCOUNT = 10_000.0
BARS = 450
DISCLAIMER = "Informativno, nije financijski savjet. NEPOTVRĐENO dok papirnato praćenje ne prođe."


def _file():  # noqa: ANN202
    return out_dir() / "donchian_ref.json"


def _bars(sym: str, now: pd.Timestamp) -> pd.DataFrame | None:
    from lab import hunt as H

    try:
        df = H.fetch(f"{sym}USDT", "H4", now - pd.Timedelta(hours=4 * BARS), now)
    except Exception:  # noqa: BLE001 — a market without data shows "nema podataka"
        return None
    df = df[df.index + pd.Timedelta(hours=4) <= now]  # closed candles only
    return df if len(df) > 150 else None


def size(entry: float, stop: float) -> dict[str, float]:
    risk = ACCOUNT * RISK_PCT / 100
    units = risk / abs(entry - stop) if entry != stop else 0.0
    return {"account": ACCOUNT, "risk_pct": RISK_PCT, "risk_usd": risk, "units": units, "notional": units * entry}


def backtest_stats() -> dict[str, dict[str, Any]]:
    """Per-market backtest of the reproduced rules (round 45A), 1 % R."""
    f = D.OUT / "crypto.json"
    if not f.exists():
        return {}
    t = pd.DataFrame(json.loads(f.read_text())["trades"])
    out = {}
    for m, g in t.groupby("market"):
        r = g["r"].to_numpy()
        out[str(m)] = {
            "n": int(len(r)),
            "mean_r": float(r.mean()),
            "win": float((r > 0).mean()),
            "pf": float(r[r > 0].sum() / -r[r <= 0].sum()) if (r <= 0).any() else None,
            "since": str(g["open"].min())[:10],
        }
    return out


def run(now: datetime | None = None) -> dict[str, Any]:
    now_ts = pd.Timestamp(now or datetime.now(UTC))
    f = _file()
    old = json.loads(f.read_text()) if f.exists() else {}
    since = old.get("since") or now_ts.floor("4h").isoformat()
    markets: list[dict[str, Any]] = []
    for m in D.CRYPTO:
        df = _bars(m, now_ts)
        if df is None:
            markets.append({"market": m, "status": "nema podataka"})
            continue
        st: dict[str, Any] = {}
        tr = D.backtest(df, D.Cfg(), D.Fees(), state=st)
        fwd = [t for t in tr if pd.Timestamp(t["signal"]) >= pd.Timestamp(since)]
        markets.append({"market": m, "status": "ok", **st, "forward": fwd})
    r = np.array([t["r"] for m in markets for t in m.get("forward", [])])
    data = {
        "since": since,
        "updated_at": now_ts.isoformat(),
        "markets": markets,
        "paper": {
            "n": int(len(r)),
            "mean_r": float(r.mean()) if len(r) else None,
            "win": float((r > 0).mean()) if len(r) else None,
        },
    }
    f.write_text(json.dumps(data, default=str))
    return data


def _px(v: float) -> str:
    return f"{v:,.2f}" if abs(v) >= 100 else f"{v:.4f}" if abs(v) >= 1 else f"{v:.6f}"


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    out = []
    for m in data.get("markets", []):
        p = m.get("pending")
        if p and pd.Timestamp(p["signal"]) >= pd.Timestamp(data["since"]):
            sz = size(p["entry"], p["stop"])
            out.append(
                (
                    f"dch:sig:{m['market']}:{p['signal']}",
                    f"NEPOTVRĐENO · {m['market']} Donchian H4: {p['side'].upper()}",
                    f"Limit {_px(p['entry'])}, SL {_px(p['stop'])} (2×ATR, ATR {_px(p['atr'])}), "
                    "trailing 3×ATR na zatvaranju, "
                    f"bez TP-a. Veličina uz {RISK_PCT} % rizika na {ACCOUNT:,.0f} USD: {sz['units']:.4g} jedinica. "
                    + ("Short traži futures račun. " if p["side"] == "short" else "")
                    + "Samo signal, bez naloga.",
                )
            )
        for t in m.get("forward", []):
            out.append(
                (
                    f"dch:close:{m['market']}:{t['signal']}",
                    f"{m['market']} Donchian H4 zatvoren: {t['r']:+.2f} R",
                    f"{t['side'].upper()} {_px(t['entry'])} → {_px(t['exit'])} (trailing stop), neto nakon troškova.",
                )
            )
    return out


def run_and_notify(db: Session) -> dict[str, Any]:
    data = run()
    sent = 0
    for key, title, body in messages(data):
        for u in db.scalars(select(User)):
            sent += notify(db, u, CATEGORY, title, body, url=URL, dedup_key=key) == "sent"
    return {"markets": len(data["markets"]), "paper": data["paper"], "sent": sent}


def _json(name: str) -> dict[str, Any] | None:
    f = D.OUT.parent / name
    return json.loads(f.read_text()) if f.exists() else None


def view() -> dict[str, Any]:
    f = _file()
    live = json.loads(f.read_text()) if f.exists() else {"markets": [], "paper": {"n": 0}, "since": None}
    stats = backtest_stats()
    for m in live.get("markets", []):
        m["backtest"] = stats.get(m["market"])
        for k in ("pending", "position"):
            if m.get(k):
                m[k]["size"] = size(m[k]["entry"], m[k]["stop"])
    crypto = _json("donchian_ref/crypto.json")
    if crypto:
        crypto = {k: v for k, v in crypto.items() if k != "trades"}
    mine = _json("donchian_ref/mine.json")
    if mine:
        mine = {
            "no_data": mine["no_data"],
            "instruments": {
                k: {kk: vv for kk, vv in v.items() if kk != "oos_trades"} for k, v in mine["instruments"].items()
            },
        }
    return {
        "live": live,
        "reproduction": crypto,
        "verify": _json("donchian_ref/verify.json"),
        "mine": mine,
        "vwap_video": _json("vwap_ema/report.json"),
        "rules": "Donchian 20 (zatvaranje iznad/ispod 20 prethodnih H4 svijeća), SMA 100 filtar smjera, ATR 14, "
        "početni SL 2×ATR, trailing 3×ATR prati zatvaranje, bez TP-a, "
        "ulaz limitom na cijeni signala (vrijedi 2 svijeće).",
        "source": "github.com/Tttiiimmm-code/trading-bot (commit d6af0f0, 18. 9. 2026.)",
        "disclaimer": DISCLAIMER,
    }
