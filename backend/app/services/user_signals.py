"""Phase 3: every user's active strategies run live and send signals (push) only to their owner.

- signals only; orders are NEVER sent (phase 4 stays locked until the forward test passes AND the owner approves)
- only signals after the strategy was activated count for the forward test (no back-filled results)
- live data: FX through the app's market source (DEMO data → no signals), crypto/gold from Binance public 5m klines,
  stocks/ETF daily from the app's source (DEMO → no signals)
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TradeSignal, User, UserStrategy
from app.services import history as H
from app.services import prop as P
from app.services.notifier import notify
from engine.stats import p_value_positive_mean

MAX_ACTIVE = 5
UNLOCK: dict[str, float] = {"n": 30, "mean_r": 0.0, "p": 0.05}
PHASE_LABEL = {
    "order_ready": "Signal: nalog spreman",
    "filled": "Ulaz bi bio izvršen",
    "closed": "Zatvoreno",
    "cancelled": "Poništeno",
    "expired": "Isteklo",
}


# ------------------------------------------------------------------ live contexts
def live_context(db: Session, symbol: str) -> tuple[Any, str, bool]:
    """(ctx | None, source/message, is_demo) with the newest closed bars."""
    from engine.strategies.context import Context

    m = H.market(db, symbol)
    if m is None:
        return None, "nepoznat simbol", False
    if m.source == "histdata":
        from app.services.trading import build_live_contexts

        ctx, res = build_live_contexts(db, [symbol])[symbol]
        if ctx is None:
            return None, f"nema podataka ({res.message})", res.is_demo
        return ctx, res.source, res.is_demo
    if m.source == "binance":
        now_ms = int(time.time() * 1000)
        now = pd.Timestamp(now_ms, unit="ms", tz="UTC")
        m5 = H._binance(symbol, "5m", now_ms - 12 * 86400 * 1000, now_ms)
        m5 = m5[m5.index + pd.Timedelta(minutes=5) <= now]  # closed bars only
        h1 = _h1_history(symbol, now.floor("h").isoformat())
        h1 = h1[h1.index + pd.Timedelta(hours=1) <= now]
        if len(m5) < 300 or len(h1) < 500:
            return None, "premalo podataka s Binancea", False
        lg, lh = H._log(m5), H._log(h1)

        # same bucketing as the backtest (engine.data.resample: H4/D/W on the 17:00 NY rollover)
        def closed(df: pd.DataFrame) -> pd.DataFrame:  # drop the bar still forming (no repainting signals)
            return df[df["close_time"] <= now]

        bars = {
            "M5": H._bars(lg, symbol, "M5"),
            "M15": H.Bars.from_frame(closed(H.resample(lg, "M15")), symbol, "M15"),
            "H1": H._bars(lh, symbol, "H1"),
        }
        for tf in ("H4", "D", "W"):
            bars[tf] = H.Bars.from_frame(closed(H.resample(lh, tf)), symbol, tf)
        return Context(bars, H.CRYPTO_COST), "Binance 5m (uživo, javni podaci)", False
    ctx, msg = H.build_context(db, symbol)
    return ctx, msg, False


@lru_cache(maxsize=16)
def _h1_history(symbol: str, hour: str) -> pd.DataFrame:
    """300 days of 1-hour klines (8 requests), refreshed once per hour per symbol."""
    end = int(pd.Timestamp(hour).timestamp() * 1000) + 3600 * 1000
    return H._binance(symbol, "1h", end - 300 * 86400 * 1000, end)


# ------------------------------------------------------------------ controls and execution quality
def _mirror(b, sig, fill_i: int, cost) -> dict:
    """The same entry in the opposite direction with the same stop/target distance (chance baseline)."""
    from app.services import controls as C
    from engine.simulator import run_signal

    ms = C.mirror(b, sig, fill_i)
    if ms is None:
        return {"status": "none"}
    out = run_signal(b, ms, cost)
    return {"status": out.status, "r": float(out.trade.r) if out.trade is not None else None}


def _detection(ctx, m, b, sig, entry: float | None, stop: float | None) -> dict:
    """When the engine first saw the signal: delay after the bar closed and the price then vs the signal price,
    in R (positive = price already moved in the trade's favour, i.e. a worse fill for a market order)."""
    fine = ctx.bars.get("M5", b)
    px = H.from_ctx_price(m, float(fine.c[-1]))
    lag = max(0, int(time.time()) - int(b.ct[sig.i]))
    risk = abs((entry or 0) - (stop or 0))
    slip = round(((px or 0) - (entry or 0)) * sig.direction / risk, 3) if risk and px is not None else None
    return {"detect_px": px, "lag_s": lag, "slip_r": slip, "entry_type": sig.entry_type}


# ------------------------------------------------------------------ engine run
def _fresh_s(tf: str) -> int:
    return max(3600, 2 * H.TF_SECONDS.get(tf, 300))


PEERS = {  # SMT pairs (round 29): the strategy compares each symbol with its pair
    "EURUSD": "GBPUSD",
    "GBPUSD": "EURUSD",
    "US500": "US100",
    "US100": "US500",
    "BTCUSDT": "ETHUSDT",
    "ETHUSDT": "BTCUSDT",
}
NEEDS_PEER = {"marko_v4"}


def _cached_context(db: Session, symbol: str, ctx_cache: dict) -> tuple[Any, str, bool]:
    if symbol not in ctx_cache:
        try:
            ctx_cache[symbol] = live_context(db, symbol)
        except Exception as exc:  # noqa: BLE001 - a source outage must not stop the other strategies
            ctx_cache[symbol] = (None, f"greška izvora: {str(exc)[:80]}", False)
    return ctx_cache[symbol]


def run_strategy(db: Session, st: UserStrategy, ctx_cache: dict, user: User) -> dict:
    from engine.simulator import simulate
    from engine.strategies.registry import StrategyConfig, generate_signals

    cfg = StrategyConfig(st.family, dict(st.params or {}))
    since = int(st.activated_at.timestamp()) if st.activated_at else int(time.time())
    out: dict = {}
    for symbol in st.symbols or []:
        ctx, src, is_demo = _cached_context(db, symbol, ctx_cache)
        if ctx is None or is_demo:
            out[symbol] = "nema podataka (DEMO izvor se ne koristi za signale)" if is_demo else src
            continue
        if st.family in NEEDS_PEER and ctx.peer is None:
            pair = PEERS.get(symbol)
            pctx, psrc, pdemo = _cached_context(db, pair, ctx_cache) if pair else (None, "nema para za SMT", False)
            if pctx is None or pdemo:
                out[symbol] = f"nema podataka za SMT par {pair or ''}: {psrc}".strip()
                continue
            ctx.peer = pctx
        if cfg.entry_tf not in ctx.bars:
            out[symbol] = f"nema {cfg.entry_tf} svijeća"
            continue
        m = H.market(db, symbol)
        assert m is not None
        b = ctx.bars[cfg.entry_tf]
        sigs = [s for s in generate_signals(ctx, cfg) if int(b.t[s.i]) >= since]
        _, outcomes = simulate(b, sigs, ctx.cost)
        now_t = int(b.ct[-1])
        n_new = 0
        for o in outcomes:
            sig = o.signal
            if sig is None or o.status == "skipped":
                continue
            bar_t = int(b.t[sig.i])
            key = f"u{st.user_id}:s{st.id}:{symbol}:{bar_t}"
            phase = {"pending": "order_ready", "open": "filled"}.get(o.status, o.status)
            entry, stop = H.from_ctx_price(m, sig.entry), H.from_ctx_price(m, sig.stop)
            target = H.from_ctx_price(m, sig.target)
            rr = abs(sig.target - sig.entry) / sig.risk if sig.target is not None and sig.risk else None
            row = db.scalar(select(TradeSignal).where(TradeSignal.key == key))
            if row is None:
                row = TradeSignal(
                    key=key,
                    strategy=st.name[:64],
                    symbol=symbol,
                    direction="long" if sig.direction > 0 else "short",
                    phase=phase,
                    entry=entry,
                    stop=stop,
                    target=target,
                    rr=rr,
                    validated=False,
                    is_demo=False,
                    data_source=src[:32],
                    meta={"bar_t": bar_t, "tf": cfg.entry_tf, **_detection(ctx, m, b, sig, entry, stop)},
                    user_id=st.user_id,
                    strategy_id=st.id,
                )
                db.add(row)
                changed = True
                n_new += 1
            else:
                changed = row.phase != phase
                row.phase = phase
            if o.trade is not None:
                row.result_r = float(o.trade.r)
                if o.status == "closed":
                    row.meta = {**(row.meta or {}), "exit_t": int(b.t[o.trade.exit_i]), "reason": o.trade.exit_reason}
            if o.fill_i is not None and (row.meta or {}).get("control", {}).get("status") != "closed":
                row.meta = {**(row.meta or {}), "control": _mirror(b, sig, o.fill_i, ctx.cost)}
            row.updated_at = datetime.now(UTC)
            db.commit()
            fresh = now_t - bar_t <= _fresh_s(cfg.entry_tf) + H.TF_SECONDS.get(cfg.entry_tf, 300)
            if changed and fresh and phase == "order_ready":
                ok, why, reasons = P.gate(db, user, symbol)
                if not ok:  # recorded for the forward test, but not pushed as an entry
                    row.meta = {**(row.meta or {}), "prop_block": [x["code"] for x in reasons], "prop_why": why}
                    db.commit()
            if changed and fresh and (row.meta or {}).get("prop_block"):
                if phase == "order_ready":
                    P.blocked_push(
                        db, user, symbol, (row.meta or {}).get("prop_why", ""), f"/moje-strategije?id={st.id}"
                    )
                continue
            if changed and fresh:
                arrow = "▲ KUPNJA" if sig.direction > 0 else "▼ PRODAJA"
                body = (
                    f"Ulaz {entry:.5g} · SL {stop:.5g} · TP {target or 0:.5g} · RR {rr or 0:.1f}"
                    + P.size_line(user, symbol, P.asset_class_of(db, symbol), entry, stop, P.eurusd(db))
                    if phase == "order_ready"
                    else PHASE_LABEL.get(phase, phase)
                    + (f" · {row.result_r:+.2f} R" if row.result_r is not None else "")
                )
                notify(
                    db,
                    user,
                    "MY_STRATEGY",
                    f"NEPOTVRĐENO · {st.name}: {symbol} {arrow}",
                    f"{body} · forward test, samo signal (bez naloga)",
                    url=f"/moje-strategije?id={st.id}",
                    dedup_key=f"us:{key}:{phase}",
                )
        out[symbol] = {"bars": len(b), "new": n_new, "source": src}
    return out


def run_all(db: Session) -> dict:
    """Worker job (every 5 min)."""
    migrate_legacy(db)
    report: dict = {}
    ctx_cache: dict = {}
    rows = db.scalars(select(UserStrategy).where(UserStrategy.status == "active")).all()
    for st in rows:
        user = db.get(User, st.user_id)
        if user is None or not user.active:
            continue
        try:
            report[f"{st.id}:{st.name}"] = run_strategy(db, st, ctx_cache, user)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            report[f"{st.id}:{st.name}"] = f"greška: {str(exc)[:160]}"
    return report


def migrate_legacy(db: Session) -> None:
    """The old single global 'active_strategy' becomes the admin's own strategy (once)."""
    from app.core import state

    act = state.get("active_strategy")
    if not isinstance(act, dict) or not act.get("family"):
        return
    admin = db.scalar(select(User).where(User.is_admin.is_(True)).order_by(User.id))
    if admin is not None:
        db.add(
            UserStrategy(
                user_id=admin.id,
                name=str(act.get("name", "Moja strategija"))[:120],
                family=act["family"],
                params=act["params"],
                ui_params=act.get("ui_params") or {},
                symbols=["EURUSD", "GBPUSD"],
                market="fx",
                tf=str(act["params"].get("tf", "M5")),
                backtest={"legacy": act.get("stats") or {}},
                status="active",
                source="legacy",
                activated_at=datetime.now(UTC),
            )
        )
        db.commit()
    state.put("active_strategy", None)


# ------------------------------------------------------------------ forward test
def forward(db: Session, st: UserStrategy) -> dict:
    rows = db.scalars(
        select(TradeSignal).where(TradeSignal.strategy_id == st.id).order_by(TradeSignal.created_at)
    ).all()
    from app.services import controls as C

    closed = [r for r in rows if r.phase == "closed" and r.result_r is not None]
    rs = np.array([r.result_r for r in closed], float)
    ctrl = [((r.meta or {}).get("control") or {}) for r in closed]
    mirror = C.paired(
        [float(r.result_r or 0.0) for r in closed],
        [c.get("r") if c.get("status") == "closed" else None for c in ctrl],
    )
    mk = [r for r in rows if (r.meta or {}).get("entry_type") == "market" and (r.meta or {}).get("slip_r") is not None]
    fresh = [r for r in mk if (r.meta or {}).get("lag_s", 1e9) <= 900]
    bt = (st.backtest or {}).get("out_of_sample") or {}
    n = len(rs)
    mean = float(rs.mean()) if n else None
    p = float(p_value_positive_mean(rs)) if n >= 2 else 1.0
    crit: dict[str, dict] = {
        "n": {"need": f"≥ {UNLOCK['n']}", "have": n, "ok": n >= UNLOCK["n"]},
        "mean_r": {
            "need": "> 0",
            "have": round(mean, 3) if mean is not None else None,
            "ok": mean is not None and mean > UNLOCK["mean_r"],
        },
        "p": {"need": f"< {UNLOCK['p']}", "have": round(p, 4), "ok": n >= 2 and p < UNLOCK["p"]},
    }
    met = all(c["ok"] for c in crit.values())
    return {
        "signals": len(rows),
        "open": sum(1 for r in rows if r.phase in ("order_ready", "filled")),
        "closed": n,
        "mean_r": mean,
        "sum_r": float(rs.sum()) if n else 0.0,
        "win": float((rs > 0).mean()) if n else None,
        "p": p,
        "equity": np.cumsum(rs).round(3).tolist(),
        "control_mirror": mirror,
        "execution_quality": {
            "market_signals": len(mk),
            "median_lag_s": float(np.median([(r.meta or {})["lag_s"] for r in mk])) if mk else None,
            "median_slip_r": float(np.median([(r.meta or {})["slip_r"] for r in fresh])) if fresh else None,
            "fresh": len(fresh),
            "note": "Kašnjenje = od zatvaranja svijeće do trenutka kad je motor vidio signal. Slippage = pomak "
            "cijene u tom trenutku u R (samo tržišni ulazi viđeni unutar 15 min).",
        },
        "expected": {"mean_r": bt.get("mean_r"), "sd_r": bt.get("sd_r"), "n_oos": bt.get("n")},
        "criteria": crit,
        "criteria_met": met,
        "execution": {
            "locked": True,
            "status": "kriteriji ispunjeni — izvršavanje i dalje zaključano dok ga izričito ne odobriš (faza 4)"
            if met
            else "zaključano: forward test još nije ispunio unaprijed zadane kriterije",
        },
        "since": st.activated_at.isoformat() if st.activated_at else None,
    }
