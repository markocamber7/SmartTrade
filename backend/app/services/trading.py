"""Trading module: runs the shipped strategy live (same engine code as the backtest) and serves history/stats."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import TradeSignal, User
from app.services import prop as P
from app.services.market import SeriesResult, get_series
from app.services.notifier import notify
from engine.costs import cost_for
from engine.data import Bars, resample
from engine.simulator import simulate
from engine.strategies.context import Context
from engine.strategies.registry import FAMILIES, StrategyConfig, generate_signals, live_state

LAB_OUTPUT = Path(__file__).resolve().parents[2] / "lab" / "output"
SHIPPED_FILE = LAB_OUTPUT / "shipped_strategy.json"
SHIPPED_TRADES = LAB_OUTPUT / "shipped_trades.json"

DEFAULT_SHIPPED = {
    "config": {"family": "ict_combo", "params": {"tf": "M5", "htf": "H1", "session": "zg", "exit": "liq", "be": False}},
    "validated": False,
    "name": "SimpleICT strategy (H1 FVG → M5 sweep → CISD)",
    "stats": {},
    "note": "Backtest još nije pokrenut.",
}
PHASE_LABEL = {
    "zone_touched": "Zona dodirnuta",
    "trigger": "Sweep / okidač",
    "order_ready": "Nalog spreman",
    "filled": "Ulaz izvršen",
    "closed": "Zatvoreno",
    "cancelled": "Poništeno",
    "expired": "Isteklo",
}


@lru_cache(maxsize=1)
def _shipped_cached(mtime: float) -> dict:
    return json.loads(SHIPPED_FILE.read_text()) if SHIPPED_FILE.exists() else DEFAULT_SHIPPED


def display_name(name: str) -> str:
    """The shared ICT strategy is shown as "SimpleICT strategy" (older lab files still carry the old name)."""
    for old in ("Markova ICT strategija", "Markova strategija", "Markova ICT", "Markova"):
        if name.startswith(old):
            return "SimpleICT strategy" + name[len(old) :]
    return name


def shipped() -> dict:
    mtime = SHIPPED_FILE.stat().st_mtime if SHIPPED_FILE.exists() else 0.0
    d = _shipped_cached(mtime)
    return {**d, "name": display_name(d.get("name", ""))}


def shipped_config() -> StrategyConfig:
    """The shared (lab-shipped) strategy. Strategies users build run per user in app.services.user_signals."""
    c = shipped()["config"]
    return StrategyConfig(c["family"], dict(c["params"]))


def m5_context(candles, symbol: str) -> tuple[Context, pd.DataFrame]:
    df = pd.DataFrame(
        {
            "open": [c.open for c in candles],
            "high": [c.high for c in candles],
            "low": [c.low for c in candles],
            "close": [c.close for c in candles],
        },
        index=pd.DatetimeIndex([c.ts for c in candles]).tz_convert("UTC"),
    )
    m5 = df.copy()
    m5["close_time"] = m5.index + pd.Timedelta(minutes=5)
    bars = {"M5": Bars.from_frame(m5, symbol, "M5")}
    for tf in ("M15", "H1", "H4", "D", "W"):
        bars[tf] = Bars.from_frame(resample(df, tf), symbol, tf)
    return Context(bars, cost_for(symbol)), df


def with_daily(db: Session, ctx: Context, symbol: str) -> Context:
    """W/D zones need months of history: replace D (and W) built from 10 days of M5 with real daily candles."""
    res = get_series(db, symbol, "1d", 400)
    if res.status != "ok" or len(res.candles) < 60:
        return ctx
    df = pd.DataFrame(
        {
            "open": [c.open for c in res.candles],
            "high": [c.high for c in res.candles],
            "low": [c.low for c in res.candles],
            "close": [c.close for c in res.candles],
        },
        index=pd.DatetimeIndex([c.ts for c in res.candles]).tz_convert("UTC"),
    )
    d = df.copy()
    d["close_time"] = d.index + pd.Timedelta(days=1)
    ctx.bars["D"] = Bars.from_frame(d, symbol, "D")
    ctx.bars["W"] = Bars.from_frame(resample(df, "W"), symbol, "W")
    ctx._cache.clear()
    return ctx


def build_live_contexts(db: Session, symbols: list[str]) -> dict[str, tuple[Context | None, SeriesResult]]:
    """Contexts for all trading symbols, linked as SMT peers (EURUSD <-> GBPUSD)."""
    out: dict[str, tuple[Context | None, SeriesResult]] = {}
    for symbol in symbols:
        res = get_series(db, symbol, "5m", 3000)
        if res.status != "ok" or len(res.candles) < 300:
            out[symbol] = (None, res)
            continue
        ctx, _ = m5_context(res.candles, symbol)
        out[symbol] = (with_daily(db, ctx, symbol), res)
    ok = [s for s, (c, _) in out.items() if c is not None]
    if len(ok) == 2:
        a, b = (out[ok[0]][0], out[ok[1]][0])
        if a is not None and b is not None:
            a.peer, b.peer = b, a
    return out


def _prefix(is_demo: bool) -> str:
    tag = "" if shipped().get("validated") else "NEPOTVRĐENO · "
    return ("[DEMO] " if is_demo else "") + tag


def _stats_line() -> str:
    st = shipped().get("stats", {}).get("pooled_all") or {}
    if not st.get("n"):
        return "backtest: nema podataka"
    return f"backtest: n={st['n']}, win {st['win'] * 100:.0f} %, prosjek {st['mean_r']:+.2f} R"


def run_live_engine(db: Session) -> dict:
    """Worker job (every 5 min): detect setups on the newest closed M5 bars and push phase alerts."""
    cfg = shipped_config()
    users = list(db.scalars(select(User).where(User.active.is_(True))))
    s = get_settings()
    report: dict = {}
    syms = [x.strip() for x in s.trading_symbols.split(",") if x.strip()]
    for symbol, (ctx, res) in build_live_contexts(db, syms).items():
        if ctx is None:
            report[symbol] = f"nema podataka ({res.message})"
            continue
        b = ctx.bars[cfg.entry_tf]
        sigs = generate_signals(ctx, cfg)
        _, outcomes = simulate(b, sigs, ctx.cost)
        recent_cut = b.t[-1] - 2 * 86400
        now_t = int(b.t[-1])
        for out in outcomes:
            sig = out.signal
            if sig is None or b.t[sig.i] < recent_cut:
                continue
            key = f"{symbol}:{cfg.id}:{int(b.t[sig.i])}"
            phase = {"pending": "order_ready", "open": "filled"}.get(out.status, out.status)
            row = db.scalar(select(TradeSignal).where(TradeSignal.key == key))
            rr = abs(sig.target - sig.entry) / sig.risk if sig.target is not None and sig.risk else None
            if row is None:
                row = TradeSignal(
                    key=key,
                    strategy=cfg.id,
                    symbol=symbol,
                    direction="long" if sig.direction > 0 else "short",
                    phase=phase,
                    entry=sig.entry,
                    stop=sig.stop,
                    target=sig.target,
                    rr=rr,
                    validated=bool(shipped().get("validated")),
                    is_demo=res.is_demo,
                    data_source=res.source,
                    meta={"phases": sig.meta.get("phases", {}), "bar_t": int(b.t[sig.i])},
                )
                db.add(row)
                changed = True
            else:
                changed = row.phase != phase
                row.phase = phase
            if out.trade is not None:
                row.result_r = out.trade.r
            row.updated_at = datetime.now(UTC)
            db.commit()
            fresh = now_t - int(b.t[sig.i]) <= 3600
            if changed and fresh:
                arrow = "▲ KUPNJA" if sig.direction > 0 else "▼ PRODAJA"
                body = (
                    f"Ulaz {sig.entry:.5f} · SL {sig.stop:.5f} · TP {sig.target or 0:.5f} · RR {rr or 0:.1f}"
                    if phase == "order_ready"
                    else f"{PHASE_LABEL.get(phase, phase)}"
                    + (f" · {row.result_r:+.2f} R" if row.result_r is not None else "")
                )
                for u in users:
                    extra = ""
                    if not res.is_demo:
                        ok, why, _ = P.gate(db, u, symbol)
                        if not ok:
                            if phase == "order_ready":
                                P.blocked_push(db, u, symbol, why, f"/signali?s={symbol}")
                            continue
                        if phase == "order_ready":
                            extra = P.size_line(
                                u, symbol, P.asset_class_of(db, symbol), sig.entry, sig.stop, P.eurusd(db)
                            )
                    notify(
                        db,
                        u,
                        "TRADING",
                        f"{_prefix(res.is_demo)}{symbol} {arrow}: {PHASE_LABEL.get(phase, phase)}",
                        f"{body}{extra} · {_stats_line()}",
                        url=f"/signali?s={symbol}",
                        dedup_key=f"trade:{key}:{phase}",
                    )
        # phases 1-2 (before an order exists)
        state = live_state(ctx, cfg)
        for d, z in (state.get("zones") or {}).items():
            zk = f"{z[0]}:{z[1]}" if isinstance(z[0], str) else str(int(ctx.bars[cfg.params.get("htf", "H1")].t[z[0]]))
            k = f"{symbol}:zone:{zk}:{d}"
            for u in users:
                notify(
                    db,
                    u,
                    "TRADING",
                    f"{_prefix(res.is_demo)}{symbol}: zona dodirnuta ({'bullish' if d > 0 else 'bearish'})",
                    f"{z[0] if isinstance(z[0], str) else 'HTF'} FVG {z[2]:.5f}–{z[3]:.5f} · čeka se sweep, SMT i CISD",
                    url=f"/signali?s={symbol}",
                    dedup_key=k,
                )
        for d, st in (state.get("active") or {}).items():
            k = f"{symbol}:sweep:{int(b.t[st['i']])}:{d}"
            for u in users:
                notify(
                    db,
                    u,
                    "TRADING",
                    f"{_prefix(res.is_demo)}{symbol}: sweep likvidnosti",
                    f"Preuzeta razina {st['level']:.5f} · čeka se CISD iznad/ispod {st['cisd']:.5f}",
                    url=f"/signali?s={symbol}",
                    dedup_key=k,
                )
        report[symbol] = {
            "bars": len(b),
            "signals_2d": sum(1 for x in sigs if b.t[x.i] >= recent_cut),
            "source": res.source,
            "demo": res.is_demo,
        }
    return report


def live_view(db: Session, symbol: str) -> dict:
    cfg = shipped_config()
    settings = get_settings()
    syms = [x.strip() for x in settings.trading_symbols.split(",") if x.strip()]
    ctxs = build_live_contexts(db, syms if symbol in syms else [symbol])
    ctx, res = ctxs[symbol]
    if ctx is None:
        return {"symbol": symbol, "status": "no_data", "message": res.message, "is_demo": res.is_demo, "candles": []}
    b = ctx.bars[cfg.entry_tf]
    state = live_state(ctx, cfg)
    sigs = generate_signals(ctx, cfg)
    _, outs = simulate(b, sigs, ctx.cost)
    show_from = max(0, len(b) - 288)
    candles = [
        {
            "time": int(b.t[i]),
            "open": float(b.o[i]),
            "high": float(b.h[i]),
            "low": float(b.l[i]),
            "close": float(b.c[i]),
        }
        for i in range(show_from, len(b))
    ]
    zones = []
    htf = cfg.params.get("htf", "H1")
    for d, z in (state.get("zones") or {}).items():
        if isinstance(z[0], str):  # ict_marko: (tf, k, bottom, top)
            start = int(ctx.bars[z[0]].t[max(z[1] - 2, 0)])
        else:
            start = int(ctx.bars[htf].t[z[0]])
        zones.append(
            {
                "from": max(start, int(b.t[0])),
                "to": int(b.t[-1]),
                "bottom": z[2],
                "top": z[3],
                "direction": d,
                "tf": z[0] if isinstance(z[0], str) else htf,
            }
        )
    markers, levels = [], []
    for o in outs:
        s = o.signal
        if s is None or s.i < show_from:
            continue
        markers.append(
            {"time": int(b.t[s.i]), "direction": s.direction, "status": o.status, "r": o.trade.r if o.trade else None}
        )
        if o.status in ("pending", "open"):
            levels = [{"price": s.entry, "title": "Ulaz"}, {"price": s.stop, "title": "SL"}]
            if s.target is not None:
                levels.append({"price": s.target, "title": "TP"})
    phase = "čeka"
    if state.get("zones"):
        phase = "zone_touched"
    if state.get("active"):
        phase = "trigger"
    if any(o.status == "pending" for o in outs if o.signal and o.signal.i >= show_from):
        phase = "order_ready"
    if any(o.status == "open" for o in outs if o.signal and o.signal.i >= show_from):
        phase = "filled"
    return {
        "symbol": symbol,
        "status": "ok",
        "is_demo": res.is_demo,
        "source": res.source,
        "candles": candles,
        "zones": zones,
        "markers": markers,
        "levels": levels,
        "phase": phase,
        "last_bar": int(b.t[-1]),
    }


# ------------------------------------------------------------------ backtest history (real HistData)
@lru_cache(maxsize=1)
def _history_cached(mtime: float) -> list[dict]:
    return json.loads(SHIPPED_TRADES.read_text()) if SHIPPED_TRADES.exists() else []


def history() -> list[dict]:
    mtime = SHIPPED_TRADES.stat().st_mtime if SHIPPED_TRADES.exists() else 0.0
    return _history_cached(mtime)


@lru_cache(maxsize=4)
def _m5_year(symbol: str, year: int) -> pd.DataFrame:
    from engine.data import load_m1

    return resample(load_m1(symbol, [year]), "M5")


def history_chart(idx: int) -> dict:
    trades = history()
    if not 0 <= idx < len(trades):
        return {"status": "no_data"}
    t = trades[idx]
    sym = t["symbol"]
    start = pd.Timestamp(t["signal_time"], unit="s", tz="UTC")
    try:
        df = _m5_year(sym, start.year)
    except FileNotFoundError:
        return {"status": "no_data", "message": "HistData datoteke nisu dostupne"}
    lo = start - timedelta(hours=10)
    hi = pd.Timestamp(t["exit_time"], unit="s", tz="UTC") + timedelta(hours=3)
    w = df[(df.index >= lo) & (df.index <= hi)]
    candles = [
        {"time": int(ts.timestamp()), "open": r.open, "high": r.high, "low": r.low, "close": r.close}
        for ts, r in w.iterrows()
    ]
    return {"status": "ok", "trade": t, "candles": candles}


def strategy_overview() -> dict:
    sh = shipped()
    cfg = shipped_config()
    spec = FAMILIES[cfg.family]
    return {
        "name": sh.get("name"),
        "id": cfg.id,
        "family": cfg.family,
        "params": cfg.params,
        "description": spec.description,
        "validated": bool(sh.get("validated")),
        "stats": sh.get("stats", {}),
        "note": sh.get("note", ""),
        "test_is_clean": bool(sh.get("test_is_clean", True)),
        "history_count": len(history()),
    }


def _np_default(o):  # pragma: no cover - json helper
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError
