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
    "marko_v4": {
        "name": "Markova v4 (H4 FVG → ERL, CISD + SMT na M15 / M30 / M5)",
        "params": {"tf": ["M5"], "kz": ["ldn_ny", "none"], "izlaz": ["ERL"]},
        "search": [],
    },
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
    "ict2022": {
        "name": "ICT 2022 model (sweep → MSS s FVG-om → ulaz FVG/CE/OTE; MMXM varijanta)",
        "params": {
            "tf": ["M5", "M15"],
            "session": ["ny_am", "london", "zg", "all"],
            "liq": ["swing", "pdhl", "asia", "H1", "H4"],
            "entry": ["fvg", "ce", "ote"],
            "htf": ["none", "H4", "D"],
            "target": ["none", "origin"],
            "izlaz": ["RR 1:2", "RR 1:3", "prvi liquidity"],
        },
        "search": ["session", "liq", "entry", "izlaz"],
    },
    "judas": {
        "name": "Judas swing / Power of 3 (Azija → lažni pomak → povratak preko ponoćnog opena)",
        "params": {
            "tf": ["M15", "M5"],
            "window": ["london", "ny_am", "both"],
            "bias": ["none", "D", "pd"],
            "target": ["none", "pdhl"],
            "izlaz": ["RR 1:2", "RR 1:3", "kraj sesije", "prethodni dan H/L"],
        },
        "search": ["window", "bias", "izlaz"],
    },
    "crt_cisd": {
        "name": "CRT + CISD (fraktalni model: H1/H4 svijeća + ulaz na nižem TF-u)",
        "params": {
            "tf": ["M15", "M5"],
            "htf_c": ["H1", "H4"],
            "session": ["all", "zg"],
            "izlaz": ["CRT raspon", "RR 1:2", "RR 1:3"],
        },
        "search": ["tf", "htf_c", "session", "izlaz"],
    },
    # ---- classic indicator strategies: work on every market (FX, crypto, gold, stocks/ETF daily)
    "rsi_rev": {
        "name": "RSI povratak (preprodano/prekupljeno → povratak, stop 1,5 × ATR)",
        "markets": "any",
        "params": {
            "tf": ["H1", "H4", "D"],
            "lo": [30, 20],
            "trend": ["none", "sma200"],
            "izlaz": ["RR 1:2", "RR 1:1.5"],
        },
        "search": ["tf", "lo", "trend", "izlaz"],
    },
    "macd_cross": {
        "name": "MACD presjek signalne linije (stop 2 × ATR)",
        "markets": "any",
        "params": {"tf": ["H1", "H4", "D"], "zero": [False, True], "izlaz": ["RR 1:2", "prateći stop"]},
        "search": ["tf", "zero", "izlaz"],
    },
    "ma_cross": {
        "name": "Presjek pomičnih prosjeka (trend)",
        "markets": "any",
        "params": {"tf": ["D", "H4"], "prosjeci": ["10/50", "20/100", "50/200"], "izlaz": ["prateći stop", "RR 1:3"]},
        "search": ["tf", "prosjeci", "izlaz"],
    },
    "donchian": {
        "name": "Donchian proboj kanala (trend)",
        "markets": "any",
        "params": {
            "tf": ["D", "H4", "H1"],
            "n": [20, 55],
            "htf": ["none", "D"],
            "izlaz": ["prateći stop", "RR 1:3"],
        },
        "search": ["tf", "n", "htf", "izlaz"],
    },
    "bollinger": {
        "name": "Bollinger povratak prema sredini",
        "markets": "any",
        "params": {
            "tf": ["H1", "D", "M15"],
            "z": [2.0, 2.5],
            "session": ["all", "zg"],
            "izlaz": ["sredina", "RR 1:1.5"],
        },
        "search": ["tf", "z", "session", "izlaz"],
    },
}
EXIT_MAP = {
    "ERL": {"exit": "htf_liq"},
    "prvi liquidity": {"exit": "htf_liq", "tp": "first"},
    "RR 1:2": {"exit": "rr2", "tp": "fixed"},
    "RR 1:3": {"exit": "rr3", "tp": "fixed"},
    "kraj sesije": {"exit": "time"},
    "Q1 raspon": {"exit": "range"},
    "prethodni dan H/L": {"exit": "range", "target": "pdhl"},
    "CRT raspon": {"exit": "crt"},
    "RR 1:1.5": {"exit": "rr1.5"},
    "prateći stop": {"exit": "trail"},
    "sredina": {"exit": "mid"},
}
INTRADAY_ONLY = {"marko_v4", "ict_marko_v31", "orb2", "quarterly", "ict2022", "judas", "crt_cisd"}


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
    if family == "rsi_rev":
        p["hi"] = 100 - p["lo"]
    if family == "ma_cross":
        fast, slow = str(p.pop("prosjeci")).split("/")
        p["fast"], p["slow"] = int(fast), int(slow)
    if family == "ict2022" and p.get("target") == "origin":
        p["exit"] = "htf_liq"  # MMXM: target the origin of the run into the sweep (min 1:2)
    if family == "marko_v4" and p.get("kz") == "none":
        p.pop("kz")  # round 29 rules (whole day)
    if family == "ict_marko_v31" and p["exit"] != "htf_liq":
        p["tp"] = "fixed"
    p["be"] = False
    for k, v in params.items():  # filters learned from manual trades (applied in registry.apply_filters)
        if k.startswith("f_") and v is not None:
            p[k] = v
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
                    **setup_meta(b, t.signal),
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


def setup_meta(b, sig) -> dict:
    """What the strategy saw (for drawing the setup on the chart): H4 FVG zone, ERL, CISD timeframe, touch time."""
    m = sig.meta or {}
    z = m.get("zone")
    if not z or "erl" not in m:
        return {}
    ph = m.get("phases") or {}
    touch = ph.get("zone_touched")
    return {
        "zone": [float(z[2]), float(z[3])],
        "erl": float(m["erl"]),
        "cisd": float(m["cisd"]),
        "cisd_tf": m.get("cisd_tf"),
        "touch_time": int(b.t[touch]) if touch is not None else None,
        "qt": list(m["qt"]) if m.get("qt") else None,
        "cisd_time": int(b.ct[sig.i]),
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
    filters = learn_filters(rows, fx)
    fams = list(FAMILIES) if family == "auto" else [family]
    grid: list[tuple[str, dict]] = []
    for fam in fams:
        spec = FAMILIES[fam]
        keys = spec["search"]
        base = {k: v[0] for k, v in spec["params"].items()}
        for combo in itertools.product(*(SEARCH_VALUES.get((fam, k), spec["params"][k]) for k in keys)):
            grid.append((fam, dict(base, **dict(zip(keys, combo, strict=True)))))
    from engine.strategies.registry import apply_filters

    ranked: list[dict[str, Any]] = []
    for n, (fam, params) in enumerate(grid):
        _job_set(job, progress=0.1 + 0.8 * n / len(grid), message=f"isprobavam pravila {n + 1}/{len(grid)}…")
        try:
            cfg = to_config(fam, params)
            cfg_f = to_config(fam, {**params, **filters})
        except ValueError:
            continue
        raw = {s: generate_signals(ctxs[s], cfg) for s in SYMBOLS}
        for with_f, c in ((False, cfg), (True, cfg_f)):
            if with_f and not filters:
                continue
            sig_list = {s: (apply_filters(ctxs[s], c, raw[s]) if with_f else raw[s]) for s in SYMBOLS}
            sigs = {s: [(int(ctxs[s].bars[c.entry_tf].t[x.i]), x.direction) for x in v] for s, v in sig_list.items()}
            hits = _match(sigs, fx)
            total = sum(len(v) for v in sigs.values())
            ranked.append(
                {
                    "family": fam,
                    "params": {**params, **(filters if with_f else {})},
                    "matched": sum(hits),
                    "hits": hits,
                    "signals": total,
                    "filters": with_f,
                }
            )
    # most of the user's trades first; then fewer extra signals (closer to how the user actually trades)
    ranked.sort(key=lambda r: (-r["matched"], r["signals"]))
    best = ranked[0] if ranked else None
    bt = None
    if best:
        _job_set(job, progress=0.92, message="backtest najbolje postavke…")
        bt = run_backtest(best["family"], best["params"], years)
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
        "family": best["family"] if best else family,
        "years": list(years),
        "summary": summary,
        "per_trade": per_trade,
        "best": {k: v for k, v in best.items() if k != "hits"} if best else None,
        "top": [{k: v for k, v in r.items() if k != "hits"} for r in ranked[:5]],
        "backtest": bt,
        "n_configs": len(ranked),
        "filters": filters,
        "strategy": (
            {
                "family": best["family"],
                "name": FAMILIES[best["family"]]["name"],
                "params": best["params"],
                "rules": (rl := rules_text(best["family"], best["params"])),
                "code": code_text(best["family"], to_config(best["family"], best["params"]).params, rl, len(fx)),
                "match": f"{best['matched']}/{len(fx)}",
            }
            if best
            else None
        ),
        "tags": {
            t: sum(1 for x in fx if t in (x.get("tags") or []))
            for t in sorted({g for x in fx for g in (x.get("tags") or [])})
        },
        "note": "Kod pronalazi postavke postojeće strategije koje ponavljaju najviše tvojih tradeova "
        "(±2 h, isti smjer). "
        "Ako ih nijedna ne ponavlja, pravilo koje koristiš nije u parametrima: izvezi tradeove i pošalji ih Claudeu da "
        "napiše novi kod. NEPOTVRĐENO.",
    }


SEARCH_VALUES = {
    ("ict_marko_v31", "session"): ["zg", "all"],
    ("ict2022", "session"): ["ny_am", "london", "zg"],
    ("ict2022", "liq"): ["swing", "pdhl", "asia"],
    ("ict2022", "entry"): ["fvg", "ote"],
}


def learn_filters(rows: list[dict], trades: list[dict]) -> dict:
    """Filters the user's trades clearly share: trading hours, daily-bias direction, minimum reward/risk."""
    out: dict[str, Any] = {}
    hours = sorted(r["zg_hour"] for r in rows if r.get("zg_hour") is not None)
    if len(hours) >= 5:
        out["f_hours"] = [float(np.floor(hours[0])), float(np.ceil(hours[-1]))]
    agree = [r["bias"].get("D") for r in rows if r["bias"].get("D") is not None]
    if agree and sum(agree) / len(agree) >= 0.8:
        out["f_dbias"] = True
    rrs = sorted(r["rr"] for r in rows if r.get("rr"))
    if len(rrs) >= 5:
        out["f_min_rr"] = round(float(np.percentile(rrs, 10)) * 0.9, 1)
    return out


VALUE_TXT = {
    "zg": "09–16 h (Zagreb)",
    "all": "cijeli dan",
    "london": "London sesija",
    "ny_am": "New York jutro",
    "ltf": "bilo koji swing na ulaznom TF-u",
    "H1": "značajni H1 swing",
    "inside": "sweep unutar HTF zone",
    "recent": "zona dodirnuta u zadnja 24 bara (sweep smije probiti zonu)",
}


def rules_text(family: str, params: dict) -> list[str]:
    p = params
    out: list[str] = []
    if family == "ict_marko_v31":
        out += [
            "Najnovija otvorena FVG zona na W/D/H4/H1 u smjeru trenda (viši TF ima prednost).",
            f"Čekaj da cijena uđe u zonu{' — samo prvi dodir (čisti trade)' if p.get('clean') else ''}.",
            f"Sweep: {VALUE_TXT.get(str(p.get('liq', 'ltf')), p.get('liq'))}; "
            f"{VALUE_TXT.get(str(p.get('zone_mode', 'inside')), '')}.",
            f"Ulaz na Markov CISD na {p.get('tf', 'M5')} "
            "(fitilj uzme high/low prethodne svijeće, tijelo zatvori iza nje), "
            f"unutar {p.get('cisd_window', 6)} svijeća.",
            "Stop iza sweepa.",
            f"Cilj: {p.get('izlaz')}.",
            f"Sesija: {VALUE_TXT.get(str(p.get('session')), p.get('session'))}.",
        ]
        if p.get("smt"):
            out.append("Potrebna SMT divergencija EURUSD/GBPUSD.")
    elif family == "orb2":
        out += [
            f"Opening range {p.get('range_min')} min na otvaranju ({p.get('session')}).",
            f"Pravilo: {VALUE_TXT.get(str(p.get('rule')), p.get('rule'))}; "
            f"stop: {p.get('stop')}; izlaz: {p.get('izlaz')}.",
        ]
    elif family == "ict2022":
        ent = {"fvg": "rub FVG-a", "ce": "sredina FVG-a (CE)", "ote": "OTE 70,5 % povlačenja pomaka"}
        liq = {"swing": "swing na ulaznom TF-u", "pdhl": "high/low prethodnog dana", "asia": "azijski raspon"}
        out += [
            f"Sweep likvidnosti: {liq.get(str(p.get('liq')), 'značajni ' + str(p.get('liq')) + ' swing')}.",
            "Pomak (displacement) zatvori iza zadnjeg potvrđenog suprotnog swinga (MSS) i ostavi FVG.",
            f"Limit ulaz: {ent.get(str(p.get('entry')), p.get('entry'))}; stop iza ekstrema sweepa.",
            f"Sesija: {VALUE_TXT.get(str(p.get('session')), p.get('session'))}; HTF trend: {p.get('htf', 'none')}.",
            "Cilj: ishodište pomaka prema sweepu (MMXM)."
            if p.get("target") == "origin"
            else f"Cilj: {p.get('izlaz')}.",
        ]
    elif family == "judas":
        out += [
            "Akumulacija: azijski raspon 19–24 h NY.",
            "Manipulacija: cijena uzme azijski high/low i ode iza ponoćnog opena (NY 00:00).",
            "Distribucija: prva svijeća koja zatvori natrag preko ponoćnog opena → ulaz suprotno, stop na ekstremu.",
            f"Prozor: {p.get('window')}; bias: {p.get('bias')}; izlaz: {p.get('izlaz')}.",
        ]
    elif family == "crt_cisd":
        out += [
            f"C1 = zadnja zatvorena {p.get('htf_c')} svijeća; C2 (u nastanku) probije C1 high/low.",
            f"Cijena se vrati u raspon C1 i {p.get('tf')} napravi CISD → ulaz prema drugoj strani C1.",
            f"Stop na ekstremu C2; izlaz: {p.get('izlaz')}; sesija: {VALUE_TXT.get(str(p.get('session')), '')}.",
        ]
    elif family == "quarterly":
        out += [
            f"Quarterly ciklus {p.get('model')} na {p.get('tf')}: Q1 raspon, Q2 sweep, ulaz {p.get('entry')}.",
            f"Izlaz: {p.get('izlaz')}.",
        ]
    if p.get("f_hours"):
        out.append(f"Samo između {p['f_hours'][0]:.0f} i {p['f_hours'][1]:.0f} h po Zagrebu (kao tvoji tradeovi).")
    if p.get("f_dbias"):
        out.append("Samo u smjeru dnevnog biasa (kao ≥ 80 % tvojih tradeova).")
    if p.get("f_min_rr"):
        out.append(f"Samo ako je cilj barem 1:{p['f_min_rr']} (kao tvoji tradeovi).")
    return out


def code_text(family: str, cfg_params: dict, rules: list[str], n_trades: int) -> str:
    lines = [
        f"# SmartTrade · generirana strategija iz tvojih {n_trades} ručnih tradeova ({datetime.now(UTC).date()})",
        "# Pravila:",
        *[f"#  {i + 1}. {r}" for i, r in enumerate(rules)],
        "# Pokreće je isti engine kao backtest i signale uživo (backend/engine/strategies). NEPOTVRĐENO.",
        "from engine.strategies.registry import StrategyConfig, generate_signals",
        "",
        "STRATEGY = StrategyConfig(",
        f'    "{family}",',
        "    {",
        *[f'        "{k}": {v!r},' for k, v in cfg_params.items()],
        "    },",
        ")",
        "",
        "",
        "def signals(ctx):",
        '    """Signali (ulaz, stop, cilj) na zatvorenim svijećama, bez gledanja unaprijed."""',
        "    return generate_signals(ctx, STRATEGY)",
    ]
    return "\n".join(lines)


def export_for_claude(trades: list[dict], analysis: dict | None) -> dict:
    return {
        "what": "SmartTrade ručni backtest: moji tradeovi s izmjerenim značajkama. "
        "Napiši pravilo/kod koje ih ponavlja.",
        "trades": trades,
        "analysis": analysis,
        "data": "HistData M1 EURUSD/GBPUSD 2022–2025 (vrijeme UTC, unix sekunde)",
    }
