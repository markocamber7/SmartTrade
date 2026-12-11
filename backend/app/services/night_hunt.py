"""Rounds 138–144 ("noćni lov"): paper tracking of every rule that passed the night hunt. Signals + push only.

Rules are data in the hunt grammar (lab/hunt.py, lab/hunt139.py), listed in lab/output/night_winners.json with their
backtest (train / validation / test) and the timing control. Data: Binance closed klines (crypto, PAXG for gold,
EURUSDT for EUR/USD). Paper trades count only from FORWARD_START. NEPOTVRĐENO, no orders.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.forward import out_dir
from app.services.notifier import notify

CATEGORY = "NIGHT_HUNT"
URL = "/tocnost"
FORWARD_START = "2026-12-12"
BINANCE = "https://data-api.binance.vision/api/v3/klines"
WINNERS = Path(__file__).resolve().parents[2] / "lab" / "output" / "night_winners.json"
INTERVAL = {"D": ("1d", 86_400), "H4": ("4h", 14_400), "H1": ("1h", 3_600)}
MIN_TRADES = 30
DISCLAIMER = "Informativno, nije financijski savjet."


def winners() -> list[dict[str, Any]]:
    return json.loads(WINNERS.read_text()) if WINNERS.exists() else []


def sigfn(grammar: str):  # noqa: ANN201
    if grammar == "138":
        from lab import hunt as H

        return H.signals
    from lab import hunt139 as L

    return L.signals


def fetch(sym: str, tf: str, weekdays_only: bool, now: datetime | None = None, get: Any = None) -> pd.DataFrame:
    """Last 1000 *closed* candles (the still-forming one is dropped); weekends removed for gold / FX proxies."""
    get = get or (lambda url, params: requests.get(url, params=params, timeout=30).json())
    iv, sec = INTERVAL[tf]
    k = get(BINANCE, {"symbol": sym, "interval": iv, "limit": 1000})
    if not isinstance(k, list) or not k:
        return pd.DataFrame(columns=["open", "high", "low", "close"])
    df = pd.DataFrame([[x[0], *map(float, x[1:5])] for x in k], columns=["t", "open", "high", "low", "close"])
    df.index = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    now_ts = pd.Timestamp(now or datetime.now(UTC))
    now_ts = now_ts.tz_localize("UTC") if now_ts.tzinfo is None else now_ts.tz_convert("UTC")
    df = df[df.index + pd.Timedelta(seconds=sec) <= now_ts]
    return df[df.index.weekday < 5] if weekdays_only else df


def track(w: dict[str, Any], frames: dict[str, pd.DataFrame], forward_start: str = FORWARD_START) -> dict[str, Any]:
    from lab.hunt138 import trade_list

    start = pd.Timestamp(forward_start, tz="UTC")
    fn = sigfn(w["grammar"])
    closed, open_, pending = [], [], []
    for sym, df in frames.items():
        if len(df) < 300:
            continue
        sig = fn(df, w["idea"])
        for t in trade_list(df, w["idea"], w["cost"], w["swap"], sig):
            if t["signal_ts"] < start:
                continue
            row = {
                "symbol": sym,
                "dir": t["dir"],
                "signal": str(t["signal_ts"]),
                "entry": t["entry"],
                "exit": t["exit"],
                "net_r": t["net_r"],
                "why": t["why"],
            }
            (open_ if t["open"] else closed).append(row)
        if sig[-1] != 0 and df.index[-1] >= start:
            from lab.hunt import atr

            a = float(atr(df["high"].to_numpy(), df["low"].to_numpy(), df["close"].to_numpy())[-1])
            c = float(df["close"].iloc[-1])
            d = int(sig[-1])
            risk = w["idea"]["stop_atr"] * a
            pending.append(
                {
                    "symbol": sym,
                    "dir": d,
                    "bar": str(df.index[-1]),
                    "ref": c,
                    "stop": c - d * risk,
                    "target": c + d * w["idea"]["target_r"] * risk if w["idea"]["target_r"] else None,
                }
            )
    x = np.array([t["net_r"] for t in closed], float)
    n = len(x)
    p = None
    if n >= 2 and x.std(ddof=1) > 0:
        p = 0.5 * math.erfc(x.mean() / (x.std(ddof=1) / math.sqrt(n)) / math.sqrt(2))
    return {
        "closed": closed[-50:],
        "open": open_,
        "pending": pending,
        "n": n,
        "mean_r": float(x.mean()) if n else None,
        "p": p,
    }


def state(n: int, mean: float | None, p: float | None) -> str:
    if n < MIN_TRADES:
        return f"premalo ({n}/{MIN_TRADES})"
    if mean is not None and mean > 0 and p is not None and p < 0.05:
        return "prolaz"
    return "pad" if (mean or 0) <= 0 else "nejasno"


def run(now: datetime | None = None, get: Any = None) -> dict[str, Any]:
    ws = winners()
    cache: dict[tuple[str, str, bool], pd.DataFrame] = {}
    rows = []
    for w in ws:
        frames = {}
        for sym in w["symbols"]:
            key = (sym, w["tf"], w["weekdays_only"])
            if key not in cache:
                try:
                    cache[key] = fetch(sym, w["tf"], w["weekdays_only"], now, get)
                except (requests.RequestException, KeyError, ValueError, TypeError):
                    cache[key] = pd.DataFrame(columns=["open", "high", "low", "close"])
            frames[sym] = cache[key]
        try:
            tr = track(w, frames)
        except (KeyError, ValueError, IndexError) as exc:
            tr = {"closed": [], "open": [], "pending": [], "n": 0, "mean_r": None, "p": None, "error": str(exc)[:120]}
        te = w["test"]
        rows.append(
            {
                "key": w["key"],
                "round": w["round"],
                "class": w["class"],
                "tf": w["tf"],
                "text": w["text"],
                "symbols": [s.replace("USDT", "") for s in w["symbols"]],
                "backtest": {"n": te["n"], "mean_r": te["mean_r"], "p": te["p"], "win": te["win"], "pf": te["pf"]},
                "control": w.get("control"),
                "manual_check": w.get("manual_check", False),
                "note": w.get("note"),
                "rank": w.get("rank"),
                **tr,
                "state": state(tr["n"], tr["mean_r"], tr["p"]),
            }
        )
    # dodatak predregistraciji: forward prolaz mora preživjeti BH-FDR preko svih pravila s >= MIN_TRADES
    ready = [r for r in rows if r["n"] >= MIN_TRADES and r["p"] is not None]
    if ready:
        from engine.stats import benjamini_hochberg

        mask, _ = benjamini_hochberg(np.array([r["p"] for r in ready]), 0.05)
        for r, ok in zip(ready, mask, strict=True):
            if r["state"] == "prolaz" and not ok:
                r["state"] = "nejasno (BH)"
    data_ok = sum(len(v) > 0 for v in cache.values())
    return {
        "rounds": f"{min(w['round'] for w in ws)}–{max(w['round'] for w in ws)}" if ws else "—",
        "forward_start": FORWARD_START,
        "criteria": f"po pravilu: ≥ {MIN_TRADES} zatvorenih papirnatih tradeova, Ø neto R > 0, p < 0,05",
        "rules": rows,
        "feeds_ok": data_ok,
        "feeds": len(cache),
        "updated_at": datetime.now(UTC).isoformat(),
    }


def messages(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    """One digest per class and bar (not one push per rule and coin)."""
    groups: dict[tuple[str, str], list[str]] = {}
    for r in data.get("rules", []):
        for q in r.get("pending", []):
            side = "LONG" if q["dir"] > 0 else "SHORT"
            groups.setdefault((r["class"], q["bar"]), []).append(
                f"{q['symbol'].replace('USDT', '')} {side} (#{r['key']})"
            )
    out = []
    for (cls, bar), items in sorted(groups.items()):
        uniq = sorted(set(items))
        out.append(
            (
                f"night:{cls}:{bar}",
                f"NEPOTVRĐENO · Noćni lov {cls}: {len(uniq)} signal(a)",
                "; ".join(uniq[:8]) + (" …" if len(uniq) > 8 else "") + f". Svijeća {bar[:16]} UTC, ulaz na "
                "otvaranju sljedeće. Papirnato, bez naloga. " + DISCLAIMER,
            )
        )
    return out


def _file():  # noqa: ANN202
    return out_dir() / "night_hunt.json"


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
    return {"rules": len(data["rules"]), "messages": len(msgs), "sent": sent, "feeds_ok": data["feeds_ok"]}


def view() -> dict:
    f = _file()
    if not f.exists():
        return {
            "status": "čeka",
            "message": "Radnik još nije pokrenuo praćenje (svaki sat u :11).",
            "rules": [],
            "winners": len(winners()),
        }
    data = json.loads(f.read_text())
    data["status"] = "ok"
    data["disclaimer"] = DISCLAIMER
    return data
