"""Backtesting section: run a strategy with chosen parameters, record manual trades, learn settings from them.

1. run_backtest(): any exposed strategy family + parameters on HistData EURUSD/GBPUSD (the same data and the same
   simulator as the lab), with costs. Results are in-sample for the years chosen → always NEPOTVRĐENO.
2. Manual trades: the user marks entry, stop and target on the chart; outcome_of() replays M1 data after the entry
   (stop checked first inside a minute, like the simulator) to get the trade's R.
3. analyse(): measures what each manual trade had in common (higher-timeframe bias, HTF FVG zone, sweep, Marko's CISD,
   session, R:R), then searches the strategy's parameter grid for the settings whose signals match the most marked
   trades (same symbol and direction, signal within ±2 h of the entry), and backtests the best one.
   Everything is deterministic code; Claude is not needed. New rule types that the parameters cannot express are
   exported (export_for_claude) so they can be written as new code.
Long jobs run in a background thread; progress is kept in app state and polled by the screen.
"""

from __future__ import annotations

import itertools
import threading
import uuid
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from app.core import state

SYMBOLS = ("EURUSD", "GBPUSD")
YEARS = (2022, 2023, 2024, 2025)
MATCH_WINDOW_S = 2 * 3600

FAMILIES: dict[str, dict[str, Any]] = {
    "ict_marko_v31": {
        "name": "Markova ICT (W/D/H4/H1 FVG → sweep → CISD)",
        "params": {
            "tf": ["M5", "M15"],
            "session": ["zg", "all", "london", "ny_am"],
            "clean": [False, True],
            "liq": ["ltf", "H1"],
            "zone_mode": ["inside", "recent"],
            "smt": [False, True],
            "narrative": [True, False],
            "cisd_window": [6, 12, 24],
            "izlaz": ["prvi liquidity", "RR 1:2", "RR 1:3"],
        },
        "search": ["tf", "session", "clean", "liq", "zone_mode", "izlaz"],
    },
    "orb2": {
        "name": "Opening Range Breakout",
        "params": {
            "tf": ["M5"],
            "session": ["ny_open", "ny_fx", "london"],
            "rule": ["breakout", "first_candle"],
            "range_min": [5, 15, 30],
            "stop": ["range", "mid"],
            "izlaz": ["RR 1:2", "RR 1:3", "kraj sesije"],
        },
        "search": ["session", "rule", "range_min", "izlaz"],
    },
    "quarterly": {
        "name": "Quarterly Theory (Q1 raspon → Q2 sweep → true open)",
        "params": {
            "tf": ["M5", "M15"],
            "model": ["ny_am", "london", "daily"],
            "entry": ["true_open", "cisd"],
            "izlaz": ["Q1 raspon", "RR 1:2", "RR 1:3"],
        },
        "search": ["tf", "model", "entry", "izlaz"],
    },
}
EXIT_MAP = {
    "prvi liquidity": {"exit": "htf_liq", "tp": "first"},
    "RR 1:2": {"exit": "rr2", "tp": "fixed"},
    "RR 1:3": {"exit": "rr3", "tp": "fixed"},
    "kraj sesije": {"exit": "time"},
    "Q1 raspon": {"exit": "range"},
}


def to_config(family: str, params: dict):
    from engine.strategies.registry import StrategyConfig

    spec = FAMILIES[family]
    p: dict[str, Any] = {}
    for k, opts in spec["params"].items():
        v = params.get(k, opts[0])
        if v not in opts:
            raise ValueError(f"{k}: dopušteno {opts}")
        p[k] = v
    ex = EXIT_MAP[p.pop("izlaz")]
    p.update(ex)
    if family == "ict_marko_v31" and p["exit"] != "htf_liq":
        p["tp"] = "fixed"
    p["be"] = False
    return StrategyConfig(family, p)


@lru_cache(maxsize=2)
def contexts(years: tuple[int, ...]):
    from lab.run import build_contexts

    return build_contexts("real", list(years))


def _week_count(t0: float, t1: float) -> float:
    return max((t1 - t0) / (7 * 86400), 1.0)


def run_backtest(family: str, params: dict, years: tuple[int, ...]) -> dict:
    from engine.simulator import simulate
    from engine.stats import summarize
    from engine.strategies.registry import generate_signals

    cfg = to_config(family, params)
    ctxs = contexts(tuple(sorted(years)))
    trades_out: list[dict] = []
    cells: dict[str, dict] = {}
    for sym in SYMBOLS:
        ctx = ctxs[sym]
        b = ctx.bars[cfg.entry_tf]
        trades, _ = simulate(b, generate_signals(ctx, cfg), ctx.cost)
        for t in trades:
            trades_out.append(
                {
                    "symbol": sym,
                    "direction": "long" if t.direction > 0 else "short",
                    "time": int(b.t[t.signal.i]),
                    "fill_time": int(b.t[t.fill_i]),
                    "exit_time": int(b.t[t.exit_i]),
                    "entry": t.entry_fill,
                    "stop": t.signal.stop,
                    "target": t.signal.target,
                    "r": round(t.r, 3),
                    "exit_reason": t.exit_reason,
                }
            )
        for y in years:
            ys = [x["r"] for x in trades_out if x["symbol"] == sym and pd.Timestamp(x["time"], unit="s").year == y]
            cells[f"{sym}/{y}"] = summarize(np.array(ys), with_ci=False)
    trades_out.sort(key=lambda x: x["time"])
    rs = np.array([x["r"] for x in trades_out])
    pooled = summarize(rs) if len(rs) else {"n": 0}
    eq = np.cumsum(rs).round(3).tolist() if len(rs) else []
    t0 = float(ctxs["EURUSD"].bars["M5"].t[0])
    t1 = float(ctxs["EURUSD"].bars["M5"].t[-1])
    return {
        "family": family,
        "name": FAMILIES[family]["name"],
        "params": params,
        "config": {"family": cfg.family, "params": cfg.params},
        "config_id": cfg.id,
        "years": list(years),
        "pooled": pooled,
        "cells": cells,
        "equity": eq,
        "trades_per_week": round(len(rs) / _week_count(t0, t1) / 1, 2),
        "trades": trades_out[-400:],
        "validated": False,
        "note": "In-sample backtest na odabranim godinama, s troškovima (spread + slippage). NEPOTVRĐENO.",
    }


# ------------------------------------------------------------------ manual trades
def outcome_of(symbol: str, t: int, direction: int, entry: float, stop: float, target: float | None) -> dict:
    """Replay M1 after the entry: stop first if a minute touches both. R without costs; open after 10 days = 'open'."""
    from engine.data import load_m1

    ts = pd.Timestamp(t, unit="s", tz="UTC")
    try:
        m1 = load_m1(symbol, [ts.year])
    except FileNotFoundError:
        return {"status": "no_data", "r": None}
    w = m1[(m1.index > ts) & (m1.index <= ts + pd.Timedelta(days=10))]
    if w.empty:
        return {"status": "no_data", "r": None}
    risk = abs(entry - stop)
    if risk <= 0:
        return {"status": "invalid", "r": None}
    lo, hi = w["low"].to_numpy(), w["high"].to_numpy()
    hit_s = (lo <= stop) if direction > 0 else (hi >= stop)
    hit_t = np.zeros(len(w), bool) if target is None else ((hi >= target) if direction > 0 else (lo <= target))
    i_s = int(np.argmax(hit_s)) if hit_s.any() else None
    i_t = int(np.argmax(hit_t)) if hit_t.any() else None
    if i_s is not None and (i_t is None or i_s <= i_t):
        return {"status": "sl", "r": -1.0, "exit_time": int(w.index[i_s].timestamp())}
    if i_t is not None and target is not None:
        return {"status": "tp", "r": round(abs(target - entry) / risk, 2), "exit_time": int(w.index[i_t].timestamp())}
    last = float(w["close"].iloc[-1])
    return {"status": "open", "r": round((last - entry) * direction / risk, 2), "exit_time": None}


def _idx_before(b, t: int) -> int:
    """Last bar CLOSED at or before t (no look-ahead)."""
    return int(np.searchsorted(b.ct, t, side="right")) - 1


def features(ctx, t: int, direction: int, entry: float, stop: float, target: float | None) -> dict:
    out: dict[str, Any] = {}
    agree: dict[str, bool | None] = {}
    for tf in ("W", "D", "H4", "H1"):
        b = ctx.bars[tf]
        k = _idx_before(b, t)
        if k < 1:
            agree[tf] = None
            continue
        mid = (b.h[k - 1] + b.l[k - 1]) / 2
        d = 1 if b.c[k] >= mid else -1
        agree[tf] = d == direction
    out["bias"] = agree
    zone = None
    for tf in ("W", "D", "H4", "H1"):
        b = ctx.bars[tf]
        k = _idx_before(b, t)
        for j in range(k, max(k - 60, 2), -1):
            if direction > 0 and b.l[j] > b.h[j - 2]:
                bot, top = b.h[j - 2], b.l[j]
            elif direction < 0 and b.h[j] < b.l[j - 2]:
                bot, top = b.h[j], b.l[j - 2]
            else:
                continue
            later_c = b.c[j + 1 : k + 1]
            filled = (later_c < bot).any() if direction > 0 else (later_c > top).any()
            if not filled and bot - (top - bot) * 0.5 <= entry <= top + (top - bot) * 0.5:
                zone = tf
                break
        if zone:
            break
    out["htf_zone"] = zone
    m5 = ctx.bars["M5"]
    k = _idx_before(m5, t)
    lo, hi = max(11, k - 36), k
    sweep_i = None
    for i in range(hi, lo, -1):
        if direction > 0 and m5.l[i] < m5.l[i - 10 : i].min() and min(m5.o[i], m5.c[i]) >= m5.l[i - 1]:
            sweep_i = i
            break
        if direction < 0 and m5.h[i] > m5.h[i - 10 : i].max() and max(m5.o[i], m5.c[i]) <= m5.h[i - 1]:
            sweep_i = i
            break
    out["sweep"] = sweep_i is not None
    cisd = False
    if sweep_i is not None:
        level = m5.h[sweep_i - 1] if direction > 0 else m5.l[sweep_i - 1]
        after = m5.c[sweep_i + 1 : k + 1]
        cisd = bool((after > level).any() if direction > 0 else (after < level).any())
    out["cisd"] = cisd
    out["zg_hour"] = float(m5.zg_hour[k]) if k >= 0 else None
    out["rr"] = round(abs(target - entry) / abs(entry - stop), 2) if target else None
    out["stop_pips"] = round(abs(entry - stop) / 0.0001, 1)
    return out


def summarize_features(rows: list[dict]) -> dict:
    n = len(rows)
    if not n:
        return {"n": 0}

    def share(pred) -> float:
        return round(sum(1 for r in rows if pred(r)) / n, 2)

    hours = [r["zg_hour"] for r in rows if r.get("zg_hour") is not None]
    rrs = [r["rr"] for r in rows if r.get("rr")]
    return {
        "n": n,
        "bias_W": share(lambda r: r["bias"].get("W")),
        "bias_D": share(lambda r: r["bias"].get("D")),
        "bias_H4": share(lambda r: r["bias"].get("H4")),
        "bias_H1": share(lambda r: r["bias"].get("H1")),
        "htf_zone": share(lambda r: r["htf_zone"] is not None),
        "zones": {tf: sum(1 for r in rows if r["htf_zone"] == tf) for tf in ("W", "D", "H4", "H1")},
        "sweep": share(lambda r: r["sweep"]),
        "cisd": share(lambda r: r["cisd"]),
        "in_9_16": share(lambda r: r.get("zg_hour") is not None and 9 <= r["zg_hour"] < 16),
        "hour_min": min(hours) if hours else None,
        "hour_max": max(hours) if hours else None,
        "rr_median": float(np.median(rrs)) if rrs else None,
        "stop_pips_median": float(np.median([r["stop_pips"] for r in rows])),
    }


def _match(signals_by_sym: dict[str, list[tuple[int, int]]], trades: list[dict]) -> list[bool]:
    hits = []
    for tr in trades:
        d = 1 if tr["direction"] == "long" else -1
        ok = any(sd == d and abs(st - tr["time"]) <= MATCH_WINDOW_S for st, sd in signals_by_sym.get(tr["symbol"], []))
        hits.append(ok)
    return hits


# ------------------------------------------------------------------ jobs
def clean(o: Any) -> Any:
    """JSON-safe: NaN/inf → None, numpy scalars → Python."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.generic):
        o = o.item()
    if isinstance(o, float) and not np.isfinite(o):
        return None
    return o


def _job_set(job: str, **kw) -> None:
    cur = state.get(f"bt_job:{job}") or {}
    cur.update(kw)
    state.put(f"bt_job:{job}", cur)


def job_status(job: str) -> dict:
    return state.get(f"bt_job:{job}") or {"status": "unknown"}


def start(kind: str, fn, *args) -> str:
    job = uuid.uuid4().hex[:12]
    _job_set(job, status="running", kind=kind, progress=0.0, started=datetime.now(UTC).isoformat())

    def runner():
        try:
            res = clean(fn(job, *args))
            _job_set(job, status="done", progress=1.0, result=res)
        except Exception as exc:  # report the failure on the screen instead of hanging
            _job_set(job, status="error", error=str(exc)[:300])

    threading.Thread(target=runner, daemon=True).start()
    return job


def job_backtest(job: str, family: str, params: dict, years: tuple[int, ...]) -> dict:
    _job_set(job, progress=0.1, message="učitavam HistData…")
    contexts(tuple(sorted(years)))
    _job_set(job, progress=0.4, message="simuliram…")
    return run_backtest(family, params, years)


def job_analyse(job: str, family: str, trades: list[dict]) -> dict:
    from engine.strategies.registry import generate_signals

    fx = [t for t in trades if t["symbol"] in SYMBOLS]
    if not fx:
        return {
            "status": "no_data",
            "message": "Analiza radi na EURUSD/GBPUSD (HistData 2022–2025). Označi tradeove na tim parovima.",
        }
    years = tuple(sorted({pd.Timestamp(t["time"], unit="s").year for t in fx} & set(YEARS)))
    if not years:
        return {"status": "no_data", "message": "Tradeovi moraju biti u razdoblju 2022–2025 (HistData)."}
    _job_set(job, progress=0.05, message="učitavam HistData…")
    ctxs = contexts(years)
    rows = []
    for t in fx:
        f = features(
            ctxs[t["symbol"]], t["time"], 1 if t["direction"] == "long" else -1, t["entry"], t["stop"], t.get("target")
        )
        rows.append({"id": t["id"], **f})
    summary = summarize_features(rows)
    spec = FAMILIES[family]
    keys = spec["search"]
    base = {k: v[0] for k, v in spec["params"].items()}
    grid = [
        dict(base, **dict(zip(keys, combo, strict=True)))
        for combo in itertools.product(*(spec["params"][k] for k in keys))
    ]
    ranked: list[dict[str, Any]] = []
    for n, params in enumerate(grid):
        _job_set(job, progress=0.1 + 0.8 * n / len(grid), message=f"pretražujem postavke {n + 1}/{len(grid)}…")
        try:
            cfg = to_config(family, params)
        except ValueError:
            continue
        sigs = {
            s: [(int(ctxs[s].bars[cfg.entry_tf].t[x.i]), x.direction) for x in generate_signals(ctxs[s], cfg)]
            for s in SYMBOLS
        }
        hits = _match(sigs, fx)
        total = sum(len(v) for v in sigs.values())
        ranked.append({"params": params, "matched": sum(hits), "hits": hits, "signals": total})
    ranked.sort(key=lambda r: (-r["matched"], r["signals"]))
    best = ranked[0] if ranked else None
    bt = None
    if best:
        _job_set(job, progress=0.92, message="backtest najbolje postavke…")
        bt = run_backtest(family, best["params"], years)
        bt.pop("trades", None)
    per_trade = []
    for t, f, hit in zip(fx, rows, best["hits"] if best else [False] * len(fx), strict=True):
        missing = []
        if not f["sweep"]:
            missing.append("nema sweepa u 3 h prije ulaza")
        if f["sweep"] and not f["cisd"]:
            missing.append("sweep bez CISD-a")
        if not f["htf_zone"]:
            missing.append("nije u HTF FVG zoni")
        if f["bias"].get("D") is False:
            missing.append("protiv D biasa")
        per_trade.append(
            {
                "id": t["id"],
                "symbol": t["symbol"],
                "direction": t["direction"],
                "time": t["time"],
                "matched": hit,
                "features": f,
                "missing": missing,
            }
        )
    return {
        "status": "ok",
        "family": family,
        "years": list(years),
        "summary": summary,
        "per_trade": per_trade,
        "best": {k: v for k, v in best.items() if k != "hits"} if best else None,
        "top": [{k: v for k, v in r.items() if k != "hits"} for r in ranked[:5]],
        "backtest": bt,
        "n_configs": len(ranked),
        "note": "Kod pronalazi postavke postojeće strategije koje ponavljaju najviše tvojih tradeova "
        "(±2 h, isti smjer). "
        "Ako ih nijedna ne ponavlja, pravilo koje koristiš nije u parametrima: izvezi tradeove i pošalji ih Claudeu da "
        "napiše novi kod. NEPOTVRĐENO.",
    }


def export_for_claude(trades: list[dict], analysis: dict | None) -> dict:
    return {
        "what": "SmartTrade ručni backtest: moji tradeovi s izmjerenim značajkama. "
        "Napiši pravilo/kod koje ih ponavlja.",
        "trades": trades,
        "analysis": analysis,
        "data": "HistData M1 EURUSD/GBPUSD 2022–2025 (vrijeme UTC, unix sekunde)",
    }
