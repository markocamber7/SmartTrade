"""Crypto daily trend (round 7 finding, NOT validated): same engine code as lab.crypto on Binance daily candles."""

from __future__ import annotations

import json
import logging
import pickle
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.services.catalog import CRYPTO_TREND_EXTRA
from app.services.forward import out_dir
from app.services.market import get_series
from app.services.notifier import notify
from engine.costs import CRYPTO_COST
from engine.data import Bars
from engine.simulator import simulate
from engine.stats import summarize
from engine.strategies.context import Context
from engine.strategies.registry import StrategyConfig, generate_signals

log = logging.getLogger(__name__)
CFG = StrategyConfig("cvd_trend", dict(be=False, cvd=False, exit="trail", n=60, tf="D"))
OUT = Path(__file__).resolve().parents[2] / "lab" / "output"
RISK_PCT = 0.25  # recommended risk per trade (positions are strongly correlated)
ACCOUNT = 10_000.0
COINS = ["BTCUSDT", "ETHUSDT"] + [f"{c}USDT" for c in CRYPTO_TREND_EXTRA]  # round 14: rule passed on the 20 extra
# round 51 (passed): point-in-time universe = top 50 USDT spot pairs by 30-day mean quote volume, ≥120 days history
BINANCE = "https://data-api.binance.vision/api/v3"
TOP = 50
MIN_DAYS = 120
STABLE = {
    "USDC", "BUSD", "TUSD", "PAX", "USDP", "DAI", "FDUSD", "USDS", "SUSD", "UST", "USTC", "EUR", "GBP", "AUD",
    "TRY", "BRL", "RUB", "BIDR", "IDRT", "NGN", "UAH", "ZAR", "PLN", "RON", "ARS", "JPY", "BKRW", "EURI", "AEUR",
    "USDE", "XUSD", "BFUSD", "USD1", "PAXG", "WBTC", "WBETH", "BETH", "USDSB", "VAI", "USDT",
}  # fmt: skip
LEVER = ("UP", "DOWN", "BULL", "BEAR")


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


def _state_file() -> Path:
    return out_dir() / "crypto_trend_state.json"


def _get(url: str, params: dict | None = None) -> Any:
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def _klines(sym: str) -> pd.DataFrame:
    rows = _get(f"{BINANCE}/klines", {"symbol": sym, "interval": "1d", "limit": 1000})
    df = pd.DataFrame(
        [[int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7])] for r in rows],
        columns=["t", "open", "high", "low", "close", "qvol"],
    )
    df.index = pd.to_datetime(df.pop("t"), unit="ms", utc=True)
    today = pd.Timestamp.now(tz="UTC").normalize()
    return df[df.index < today]  # completed days only


def _coin_from_frame(sym: str, df: pd.DataFrame) -> dict:
    """Same rule and engine as `view` on a frame of completed daily candles."""
    lg = np.log(df[["open", "high", "low", "close"]])
    lg["close_time"] = lg.index + pd.Timedelta(days=1)
    ctx = Context({"D": Bars.from_frame(lg, sym, "D")}, CRYPTO_COST)
    return _coin_dict(sym, ctx, float(df["close"].iloc[-1]), "binance", False)


def refresh_universe(fetch: Any = None) -> dict:
    """Daily: rank all trading USDT spot pairs, keep the round-51 universe, store positions. Network-heavy."""
    fetch = fetch or _klines
    info = _get(f"{BINANCE}/exchangeInfo", {"permissions": "SPOT"})
    cands = [
        x["symbol"]
        for x in info["symbols"]
        if x["quoteAsset"] == "USDT"
        and x.get("status") == "TRADING"
        and x["baseAsset"] not in STABLE
        and not x["baseAsset"].endswith(LEVER)
    ]
    f = _state_file()
    prev: dict[str, Any] = json.loads(f.read_text()) if f.exists() else {}
    held = {c["symbol"] for c in prev.get("coins", []) if c.get("position")}
    frames: dict[str, pd.DataFrame] = {}
    vol: dict[str, float] = {}
    for sym in cands:
        try:
            df = fetch(sym)
        except Exception:  # noqa: BLE001 — one bad symbol must not stop the ranking
            continue
        time.sleep(0.05)
        if len(df) >= MIN_DAYS:
            frames[sym] = df
            vol[sym] = float(df["qvol"].iloc[-30:].mean())
    top = sorted(vol, key=lambda k: vol[k], reverse=True)[:TOP]
    today = str(pd.Timestamp.now(tz="UTC").date())
    added = dict(prev.get("added", {}))
    for sym in top:
        added.setdefault(sym, today)
    coins = [_coin_from_frame(sym, frames[sym]) for sym in sorted(set(top) | (held & set(frames)))]
    for c in coins:
        c["in_universe"] = c["symbol"] in top
        c["in_universe_since"] = added.get(c["symbol"])
    state = {"date": today, "universe": top, "added": added, "coins": coins, "candidates": len(cands)}
    f.write_text(json.dumps(state))
    return state


def _coin_dict(sym: str, ctx: Context, price: float, source: str, is_demo: bool) -> dict:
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

    def _t(t: Any) -> dict:
        return {
            "direction": "long" if t.direction > 0 else "short",
            "entry_date": str(pd.Timestamp(b.t[t.fill_i], unit="s").date()),
            "exit_date": str(pd.Timestamp(b.t[t.exit_i], unit="s").date()),
            "r": float(t.r),
        }

    return {
        "symbol": sym,
        "status": "ok",
        "_closed": [_t(t) for t in trades],
        "is_demo": is_demo,
        "source": source,
        "price": price,
        "position": cur,
        "recent": [{**_t(t), "r": round(t.r, 2)} for t in reversed(trades[-8:])],
    }


def _coins_42(db: Session) -> list[dict]:
    coins = []
    for sym in COINS:
        res = get_series(db, sym, "1d", 1000)
        if res.status != "ok" or len(res.candles) < 100:
            coins.append({"symbol": sym, "status": "no_data", "message": res.message, "is_demo": res.is_demo})
            continue
        ctx = _ctx(res.candles, sym)
        coins.append(_coin_dict(sym, ctx, float(res.candles[-1].close), res.source, res.is_demo))
    return coins


def view(db: Session) -> dict:
    f = _state_file()
    state = json.loads(f.read_text()) if f.exists() else None
    if state and state.get("coins"):
        coins = state["coins"]
        name = f"Kripto dnevni trend (top {TOP} po prometu, svemir {state['date']})"
    else:
        coins = _coins_42(db)
        name = "Kripto dnevni trend (42 coina; svemir top 50 se računa jednom dnevno)"
    return {
        "name": name,
        "validated": False,
        "rule": "Svaki dan: ako je cijena viša nego prije 60 dana → long (niža → short); SL 2×ATR, zatim "
        "trailing stop 3×ATR. Jedan trade po coinu.",
        "note": "Zaključano pravilo prošlo je predregistrirani test DVAPUT, na dva neovisna skupa od 20 nikad gledanih "
        "coinova (n = 1158, Ø +0,122 R, p = 0,001; n = 981, Ø +0,118 R, p = 0,004). Portfelj 42 coina 2020–2026: "
        "~5,8 tradeova tjedno, win 43 %. Preporučeni rizik 0,25 % po tradeu (pozicije su jako korelirane: do 41 "
        "otvorenih istovremeno) → "
        "~12 % godišnje, najveći pad ~24 %, 2024. ≈ −21 %. Krug 51 (bez pristranosti preživljavanja: svi Binance USDT "
        "parovi uključujući 192 ugašena, svaki dan top 50 po prometu, 2018–2026): n = 2734, Ø +0,098 R, p = 0,00004, "
        "7 od 9 godina pozitivno, plato n 20–120 pozitivan, suprotno pravilo −0,02 R. Zato se prati svemir top 50 po "
        "prometu. 2024. bila je loša (−0,22 R/trade). NEPOTVRĐENO dok forward test ne potvrdi.",
        "stats": backtest_stats(),
        "paper": paper_view(),
        "coins": coins,
        "disclaimer": "Informativno, nije financijski savjet.",
    }


def _paper_file() -> Path:
    return out_dir() / "crypto_trend_paper.json"


def paper_view() -> dict:
    f = _paper_file()
    if not f.exists():
        return {"since": None, "n": 0, "mean_r": None, "win": None, "trades": [], "open": 0}
    d = json.loads(f.read_text())
    r = np.array([t["r"] for t in d["trades"]])
    return {
        "since": d["since"],
        "n": int(len(r)),
        "mean_r": float(r.mean()) if len(r) else None,
        "win": float((r > 0).mean()) if len(r) else None,
        "total_r": float(r.sum()) if len(r) else 0.0,
        "trades": sorted(d["trades"], key=lambda t: t["exit_date"], reverse=True)[:40],
        "open": d.get("open", 0),
        "backtest_mean_r": 0.12,
    }


def update_paper(coins: list[dict], today: str) -> list[dict]:
    """Record closed trades whose entry came after paper tracking started (real data only). Returns new ones."""
    f = _paper_file()
    d: dict[str, Any] = json.loads(f.read_text()) if f.exists() else {"since": today, "trades": []}
    seen = {(t["symbol"], t["entry_date"]) for t in d["trades"]}
    new = []
    for c in coins:
        if c.get("status") != "ok" or c.get("is_demo"):
            continue
        for t in c.get("_closed", []):
            start = max(d["since"], c.get("in_universe_since") or d["since"])
            if t["entry_date"] >= start and (c["symbol"], t["entry_date"]) not in seen:
                rec = {"symbol": c["symbol"], **t}
                d["trades"].append(rec)
                new.append(rec)
    d["open"] = sum(1 for c in coins if c.get("position") and not c.get("is_demo"))
    f.write_text(json.dumps(d))
    return new


def size(entry: float, stop: float) -> dict[str, float]:
    risk = ACCOUNT * RISK_PCT / 100
    units = risk / abs(entry - stop) if entry != stop else 0.0
    return {"risk_usd": risk, "units": units, "notional": units * entry}


def run_and_notify(db: Session) -> dict:
    try:
        refresh_universe()
    except Exception as exc:  # noqa: BLE001 — fall back to the previous state / 42-coin list
        log.warning("crypto_trend universe refresh failed: %s", exc)
    v = view(db)
    new = update_paper(v["coins"], str(pd.Timestamp.now(tz="UTC").date()))
    users = list(db.scalars(select(User)))
    sent = 0
    for c in v["coins"]:
        pos = c.get("position")
        if not pos or c.get("in_universe") is False or pos["since"] < (c.get("in_universe_since") or ""):
            continue
        for u in users:
            pre = "[DEMO] " if c.get("is_demo") else ""
            r = notify(
                db,
                u,
                "CRYPTO_TREND",
                f"{pre}NEPOTVRĐENO · {c['symbol']} dnevni trend: {pos['direction'].upper()}",
                f"Od {pos['since']} · ulaz ~{pos['entry']:.4g} · početni SL {pos['initial_stop']:.4g}, zatim trailing "
                f"3×ATR. Uz {RISK_PCT} % rizika na {ACCOUNT:,.0f} USD: "
                f"{size(pos['entry'], pos['initial_stop'])['units']:.4g} jedinica. Samo signal, bez naloga.",
                url="/ulaganja?tab=trend",
                dedup_key=f"ctrend:{c['symbol']}:{pos['since']}:{pos['direction']}",
            )
            sent += r == "sent"
    for t in new:
        for u in users:
            r = notify(
                db,
                u,
                "CRYPTO_TREND",
                f"{t['symbol']} dnevni trend zatvoren: {t['r']:+.2f} R",
                f"{t['direction'].upper()} {t['entry_date']} → {t['exit_date']} (papirnato, neto nakon troškova).",
                url="/ulaganja?tab=trend",
                dedup_key=f"ctrend:close:{t['symbol']}:{t['entry_date']}",
            )
            sent += r == "sent"
    return {"coins": len(v["coins"]), "sent": sent, "paper_new": len(new)}
