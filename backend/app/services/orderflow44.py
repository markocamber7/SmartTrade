"""Round 44: order flow research results and the live-only model E (paper).

Model E (order book imbalance + liquidity sweep reversal) cannot be backtested: Binance keeps no free order book
history. So it runs only forward, on paper, from the day it was switched on: every minute it reads the last closed
1-minute candle and the current order book of BTCUSDT / ETHUSDT and records a paper trade when both agree.
No push and no orders until it passes the round 44 criteria on its own forward trades.
"""

from __future__ import annotations

import json
import urllib.request
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd

from app.services.forward import out_dir
from lab import orderflow44 as L

MARKETS = ["BTCUSDT", "ETHUSDT"]
SWEEP_BARS = 60  # sweep: below the lowest low of the previous 60 one-minute candles, then a close back above
BAND = 0.0025  # order book levels within ±0.25 % of mid
IMB_MIN = 0.2  # (bids − asks) / (bids + asks) at least +0.2 for a long (−0.2 short)
TP_R = 2.0
MAX_MIN = 60
COST = L.CRYPTO_COST
DISCLAIMER = "Informativno, nije financijski savjet. NEPOTVRĐENO: samo istraživanje i papirnato praćenje."
RULES_E = (
    "Model E (samo uživo): zadnja zatvorena 1-min svijeća probije najniži low prethodnih 60 svijeća i zatvori iznad "
    "(short zrcalno), a order book unutar ±0,25 % od sredine ima neravnotežu kupaca ≥ +0,2 (prodavača ≤ −0,2). "
    "Ulaz na zatvaranju, SL iza sweepa − 0,1 ATR, TP 2 R, najviše 60 min, trošak 0,18 %. Bez pusha i bez naloga."
)


def _file():  # noqa: ANN202
    return out_dir() / "orderflow44_live.json"


def _get(url: str) -> Any:
    with urllib.request.urlopen(url, timeout=20) as r:  # noqa: S310 — fixed https host
        return json.loads(r.read())


def book_imbalance(depth: dict[str, Any]) -> float | None:
    bids = np.array(depth.get("bids") or [], dtype=float).reshape(-1, 2)
    asks = np.array(depth.get("asks") or [], dtype=float).reshape(-1, 2)
    if not len(bids) or not len(asks):
        return None
    mid = (bids[0, 0] + asks[0, 0]) / 2
    b = bids[bids[:, 0] >= mid * (1 - BAND), 1].sum()
    a = asks[asks[:, 0] <= mid * (1 + BAND), 1].sum()
    return float((b - a) / (b + a)) if b + a > 0 else None


def sweep(m1: pd.DataFrame) -> tuple[int, float] | None:
    """(side, stop) if the last candle swept the 60-candle low/high and closed back inside."""
    if len(m1) < SWEEP_BARS + 15:
        return None
    h, lo, c = (m1[k].to_numpy(float) for k in ("high", "low", "close"))
    prev = np.r_[c[0], c[:-1]]
    atr = float(np.mean(np.maximum.reduce([h - lo, abs(h - prev), abs(lo - prev)])[-14:]))
    ref_lo, ref_hi = lo[-SWEEP_BARS - 1 : -1].min(), h[-SWEEP_BARS - 1 : -1].max()
    if lo[-1] < ref_lo < c[-1]:
        return 1, lo[-1] - 0.1 * atr
    if h[-1] > ref_hi > c[-1]:
        return -1, h[-1] + 0.1 * atr
    return None


def resolve(t: dict[str, Any], m1: pd.DataFrame) -> dict[str, Any] | None:
    """Close a paper trade on later 1-minute candles (stop first when both are touched)."""
    s = 1 if t["side"] == "long" else -1
    after = m1[m1.index > pd.Timestamp(t["signal"])]
    risk = (t["entry"] - t["stop"]) * s
    for i, (ts, row) in enumerate(after.iterrows()):
        if (row.low <= t["stop"]) if s > 0 else (row.high >= t["stop"]):
            px, why = t["stop"], "SL"
        elif (row.high >= t["tp"]) if s > 0 else (row.low <= t["tp"]):
            px, why = t["tp"], "TP"
        elif i + 1 >= MAX_MIN:
            px, why = float(row.close), "vrijeme"
        else:
            continue
        return t | {"exit": px, "closed": str(ts), "why": why, "r": ((px - t["entry"]) * s - COST * t["entry"]) / risk}
    return None


def run(now: datetime | None = None) -> dict[str, Any]:
    from lab import hunt as H

    now_ts = pd.Timestamp(now or datetime.now(UTC))
    f = _file()
    st = json.loads(f.read_text()) if f.exists() else {}
    st.setdefault("since", now_ts.isoformat())
    st.setdefault("open", [])
    st.setdefault("closed", [])
    st["markets"] = {}
    H.INTERVAL.setdefault("M1", ("1m", 60_000))
    for m in MARKETS:
        try:
            m1 = H.fetch(m, "M1", now_ts - pd.Timedelta(minutes=SWEEP_BARS + MAX_MIN + 30), now_ts)
            depth = _get(f"https://data-api.binance.vision/api/v3/depth?symbol={m}&limit=1000")
        except Exception:  # noqa: BLE001 — shown as "nema podataka"
            st["markets"][m] = {"status": "nema podataka"}
            continue
        imb = book_imbalance(depth)
        sw = sweep(m1)
        st["markets"][m] = {
            "status": "ok",
            "imbalance": imb,
            "last": str(m1.index[-1]),
            "price": float(m1.close.iloc[-1]),
        }
        still = []
        for t in st["open"]:
            if t["market"] != m:
                still.append(t)
                continue
            done = resolve(t, m1)
            (st["closed"].append(done) if done else still.append(t))
        st["open"] = still
        busy = any(t["market"] == m for t in st["open"])
        if sw and imb is not None and not busy and imb * sw[0] >= IMB_MIN:
            s, stop = sw
            e = float(m1.close.iloc[-1])
            if (e - stop) * s > 0:
                st["open"].append(
                    {
                        "market": m,
                        "side": "long" if s > 0 else "short",
                        "signal": str(m1.index[-1]),
                        "entry": e,
                        "stop": stop,
                        "tp": e + s * TP_R * abs(e - stop),
                        "imbalance": imb,
                    }
                )
    r = np.array([t["r"] for t in st["closed"]])
    st["paper"] = {
        "n": int(len(r)),
        "mean_r": float(r.mean()) if len(r) else None,
        "win": float((r > 0).mean()) if len(r) else None,
    }
    st["updated_at"] = now_ts.isoformat()
    st["closed"] = st["closed"][-500:]
    f.write_text(json.dumps(st, default=str))
    return {"open": len(st["open"]), "paper": st["paper"]}


def job(_db: Any) -> dict[str, Any]:
    return run()


def view() -> dict[str, Any]:
    rep = L.OUT / "report.json"
    report = json.loads(rep.read_text()) if rep.exists() else None
    if report:
        for g in report.get("groups", {}).values():
            for v in g.values():
                v["trades_oos"] = v.get("trades_oos", [])[-60:]
    f = _file()
    live = json.loads(f.read_text()) if f.exists() else None
    if live:
        live["closed"] = live.get("closed", [])[-50:]
    return {"report": report, "live_e": live, "rules_e": RULES_E, "descr": L.DESCR, "disclaimer": DISCLAIMER}
