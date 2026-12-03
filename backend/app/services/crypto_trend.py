"""Crypto daily trend (round 7 finding, NOT validated): same engine code as lab.crypto on Binance daily candles."""

from __future__ import annotations

import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.catalog import CRYPTO_TREND_EXTRA
from app.services.market import get_series
from app.services.notifier import notify
from engine.costs import CRYPTO_COST
from engine.data import Bars
from engine.simulator import simulate
from engine.stats import summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals

CFG = StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D"))
OUT = Path(__file__).resolve().parents[2] / "lab" / "output"
COINS = ["BTCUSDT", "ETHUSDT"] + [f"{c}USDT" for c in CRYPTO_TREND_EXTRA]  # round 14: rule passed on the 20 extra


def backtest_stats() -> dict:
    cells: dict = {}
    allr: list[float] = []
    cache = OUT / "cache" / "crypto_round7_r.pkl"
    if cache.exists():
        res = pickle.loads(cache.read_bytes()).get(CFG.id, {})
        for s in COINS:
            for p in ("train", "val"):
                r = res.get(s, {}).get(p, [])
                cells[f"{s}/{p}"] = summarize(np.array(r))
                allr += r
    test = OUT / "crypto_test_results.json"
    if test.exists():
        t = json.loads(test.read_text()).get(CFG.id, {})
        for s in COINS:
            r = t.get("r", {}).get(s, [])
            cells[f"{s}/test"] = summarize(np.array(r))
            allr += r
    uni = OUT / "round14_crypto_universe.json"
    uni2 = OUT / "round19_crypto_universe2.json"
    if uni.exists():
        u = json.loads(uni.read_text())
        cells["20 novih coina/test 1 (2018–26)"] = u["pooled"]
        if uni2.exists():
            cells["20 drugih coina/test 2 (2018–26)"] = json.loads(uni2.read_text())["pooled"]
        port = OUT / "crypto_portfolio.json"
        pooled = u["pooled"]
        if port.exists():
            pa = json.loads(port.read_text())["all_2020"]
            pooled = {"n": pa["n"], "win": pa["win"], "mean_r": pa["mean_r"], "ci": [None, None], "max_dd_r": 0.0}
        return {"cells": cells, "pooled_all": pooled}
    return {"cells": cells, "pooled_all": summarize(np.array(allr))}


def _ctx(candles, sym: str) -> Context:
    df = pd.DataFrame(
        {k: np.log([getattr(c, k) for c in candles]) for k in ("open", "high", "low", "close")},
        index=pd.DatetimeIndex([c.ts for c in candles]).tz_convert("UTC"),
    )
    df["close_time"] = df.index + pd.Timedelta(days=1)
    return Context({"D": Bars.from_frame(df, sym, "D")}, CRYPTO_COST)


def view(db: Session) -> dict:
    coins = []
    for sym in COINS:
        res = get_series(db, sym, "1d", 1000)
        if res.status != "ok" or len(res.candles) < 100:
            coins.append({"symbol": sym, "status": "no_data", "message": res.message, "is_demo": res.is_demo})
            continue
        ctx = _ctx(res.candles, sym)
        b = ctx.bars["D"]
        trades, outs = simulate(b, generate_signals(ctx, CFG), ctx.cost)
        cur = None
        for o in outs:
            if o.status in ("open", "pending") and o.signal is not None:
                s = o.signal
                cur = {
                    "direction": "long" if s.direction > 0 else "short",
                    "since": str(pd.Timestamp(b.t[s.i], unit="s").date()),
                    "entry": float(np.exp(s.entry)),
                    "initial_stop": float(np.exp(s.stop)),
                    "trail_pct": float(s.trail_atr or 0) * 100,
                }
        recent = [
            {
                "direction": "long" if t.direction > 0 else "short",
                "entry_date": str(pd.Timestamp(b.t[t.fill_i], unit="s").date()),
                "exit_date": str(pd.Timestamp(b.t[t.exit_i], unit="s").date()),
                "r": round(t.r, 2),
            }
            for t in trades[-8:]
        ]
        coins.append(
            {
                "symbol": sym,
                "status": "ok",
                "is_demo": res.is_demo,
                "source": res.source,
                "price": float(res.candles[-1].close),
                "position": cur,
                "recent": list(reversed(recent)),
            }
        )
    return {
        "name": "Kripto dnevni trend (42 coina)",
        "validated": False,
        "rule": "Svaki dan: ako je cijena viša nego prije 60 dana → long (niža → short); SL 2×ATR, zatim "
        "trailing stop 3×ATR. Jedan trade po coinu.",
        "note": "Zaključano pravilo prošlo je predregistrirani test DVAPUT, na dva neovisna skupa od 20 nikad gledanih "
        "coinova (n = 1158, Ø +0,122 R, p = 0,001; n = 981, Ø +0,118 R, p = 0,004). Portfelj 42 coina 2020–2026: "
        "~5,8 tradeova tjedno, win 43 %. Preporučeni rizik 0,25 % po tradeu (pozicije su jako korelirane: do 41 "
        "otvorenih istovremeno) → "
        "~12 % godišnje, najveći pad ~24 %, 2024. ≈ −21 %. Rizik: preživjeli coinovi u uzorku. NEPOTVRĐENO dok forward "
        "test ne potvrdi.",
        "stats": backtest_stats(),
        "coins": coins,
        "disclaimer": "Informativno, nije financijski savjet.",
    }


def run_and_notify(db: Session) -> dict:
    v = view(db)
    users = list(db.scalars(select(User)))
    sent = 0
    for c in v["coins"]:
        pos = c.get("position")
        if not pos:
            continue
        for u in users:
            pre = "[DEMO] " if c.get("is_demo") else ""
            r = notify(
                db,
                u,
                "CRYPTO_TREND",
                f"{pre}NEPOTVRĐENO · {c['symbol']} dnevni trend: {pos['direction'].upper()}",
                f"Od {pos['since']} · ulaz ~{pos['entry']:.2f} · početni SL {pos['initial_stop']:.2f}",
                url="/ulaganja?tab=trend",
                dedup_key=f"ctrend:{c['symbol']}:{pos['since']}:{pos['direction']}",
            )
            sent += r == "sent"
    return {"coins": len(v["coins"]), "sent": sent}
