"""Strategy builder for every user and every market.

1. analyse(): the user's ~10 dry-run trades from the replay chart (any market) → measured features + a search over
   the strategy families that can run on that market for the settings whose signals repeat the most of the trades.
2. backtest(): the chosen strategy on the market's full history with a chronological 70/30 split (first 70 % of the
   time = in-sample, last 30 % = out-of-sample). Always NEPOTVRĐENO: the forward test after activation decides.
Deterministic code only; no data is invented (a market without data is skipped and reported).
"""

from __future__ import annotations

import itertools
import math
from typing import Any

import numpy as np
import pandas as pd

from app.services import backtest_lab as BL
from app.services import history as H

TRAIN_SHARE = 0.7
MIN_N = 30
CRYPTO_BT_DAYS = 730
SUSPICIOUS = "PF > 2 ili win > 70 % tretira se kao bug dok se ne dokaže suprotno (look-ahead, troškovi, podaci)."


# ------------------------------------------------------------------ which family runs where
def compatible(family: str, m: H.Market) -> bool:
    return m.intraday or family not in BL.INTRADAY_ONLY


def options_for(family: str, m: H.Market) -> dict[str, list]:
    """Parameter options of a family on a market (daily-only markets: tf = D, no session filter)."""
    opts = {k: list(v) for k, v in BL.FAMILIES[family]["params"].items()}
    if "tf" in opts:
        opts["tf"] = [t for t in opts["tf"] if t in m.tfs]
    if not m.intraday and "session" in opts:
        opts["session"] = ["all"]
    return opts


def config_for(family: str, params: dict, m: H.Market):
    opts = options_for(family, m)
    if not compatible(family, m) or ("tf" in opts and not opts["tf"]):
        raise ValueError(f"{BL.FAMILIES[family]['name']} ne radi na {m.label} (treba unutardnevne podatke)")
    p = dict(params)
    for k, v in opts.items():
        if p.get(k) not in v:
            p[k] = v[0]
    return BL.to_config(family, p), p


# ------------------------------------------------------------------ contexts
_CTX: dict[tuple, tuple[Any, str]] = {}


def context(db: Any, symbol: str, start: pd.Timestamp | None, end: pd.Timestamp | None, progress=None):
    m = H.market(db, symbol)
    if m is None:
        return None, "nepoznat simbol"
    if m.source == "histdata":
        ys = tuple(y for y in BL.YEARS if (start is None or y >= start.year) and (end is None or y <= end.year))
        if not ys:
            return None, "HistData pokriva 2022–2025"
        try:
            return BL.contexts(ys)[symbol], "HistData M1"
        except FileNotFoundError:
            return None, "HistData datoteke nisu dostupne"
    key = (symbol, start.date() if start is not None else None, end.date() if end is not None else None)
    if key not in _CTX:
        if len(_CTX) > 8:
            _CTX.clear()
        _CTX[key] = H.build_context(db, symbol, start, end, progress)
    return _CTX[key]


# ------------------------------------------------------------------ trade features (any market)
def _idx_before(b, t: int) -> int:
    return int(np.searchsorted(b.ct, t, side="right")) - 1


def features(ctx, m: H.Market, t: int, direction: int, entry: float, stop: float, target: float | None) -> dict:
    """What the trade had in common with the market (closed bars only). Prices already in context units."""
    out: dict[str, Any] = {}
    agree: dict[str, bool | None] = {}
    for tf in ("W", "D", "H4", "H1"):
        if tf not in ctx.bars:
            continue
        b = ctx.bars[tf]
        k = _idx_before(b, t)
        if k < 1:
            agree[tf] = None
            continue
        mid = (b.h[k - 1] + b.l[k - 1]) / 2
        agree[tf] = (1 if b.c[k] >= mid else -1) == direction
    out["bias"] = agree
    zone = None
    for tf in ("W", "D", "H4", "H1"):
        if tf not in ctx.bars or zone:
            continue
        b = ctx.bars[tf]
        k = _idx_before(b, t)
        for j in range(k, max(k - 60, 2), -1):
            if direction > 0 and b.l[j] > b.h[j - 2]:
                bot, top = b.h[j - 2], b.l[j]
            elif direction < 0 and b.h[j] < b.l[j - 2]:
                bot, top = b.h[j], b.l[j - 2]
            else:
                continue
            later = b.c[j + 1 : k + 1]
            filled = (later < bot).any() if direction > 0 else (later > top).any()
            if not filled and bot - (top - bot) * 0.5 <= entry <= top + (top - bot) * 0.5:
                zone = tf
                break
    out["htf_zone"] = zone
    ltf = next(tf for tf in ("M5", "M15", "H1", "D") if tf in ctx.bars)
    lb = ctx.bars[ltf]
    k = _idx_before(lb, t)
    sweep_i = None
    for i in range(k, max(11, k - 36), -1):
        if direction > 0 and lb.l[i] < lb.l[i - 10 : i].min() and min(lb.o[i], lb.c[i]) >= lb.l[i - 1]:
            sweep_i = i
            break
        if direction < 0 and lb.h[i] > lb.h[i - 10 : i].max() and max(lb.o[i], lb.c[i]) <= lb.h[i - 1]:
            sweep_i = i
            break
    out["sweep"] = sweep_i is not None
    cisd = False
    if sweep_i is not None:
        level = lb.h[sweep_i - 1] if direction > 0 else lb.l[sweep_i - 1]
        after = lb.c[sweep_i + 1 : k + 1]
        cisd = bool((after > level).any() if direction > 0 else (after < level).any())
    out["cisd"] = cisd
    out["zg_hour"] = float(lb.zg_hour[k]) if (k >= 0 and m.intraday) else None
    risk = abs(entry - stop)
    out["rr"] = round(abs(target - entry) / risk, 2) if target and risk else None
    out["stop_pips"] = round(risk / 0.0001, 1) if not m.log_prices else None
    out["stop_pct"] = round(risk * 100, 2) if m.log_prices else round(risk / entry * 100, 3)
    return out


def summarize_features(rows: list[dict]) -> dict:
    s = BL.summarize_features([{**r, "stop_pips": r.get("stop_pips") or 0.0} for r in rows])
    if rows and all(r.get("stop_pips") is None for r in rows):
        s["stop_pips_median"] = None
    if rows:
        s["stop_pct_median"] = float(np.median([r["stop_pct"] for r in rows]))
    return s


# ------------------------------------------------------------------ outcome of a marked trade (any market)
def outcome(db: Any, symbol: str, t: int, direction: int, entry: float, stop: float, target: float | None) -> dict:
    m = H.market(db, symbol)
    if m is None:
        return {"status": "no_data", "r": None}
    try:
        w = H.after(db, symbol, t, 10 if m.intraday else 120)
    except Exception:  # noqa: BLE001 - network problems: report, never guess
        return {"status": "no_data", "r": None}
    if w is None or w.empty:
        return {"status": "no_data", "r": None}
    risk = abs(entry - stop)
    if risk <= 0:
        return {"status": "invalid", "r": None}
    lo, hi = w["low"].to_numpy(float), w["high"].to_numpy(float)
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


# ------------------------------------------------------------------ analysis of the user's trades
def _signals(ctx, cfg):
    from engine.strategies.registry import generate_signals

    return generate_signals(ctx, cfg)


def _window_s(cfg) -> int:
    return max(2 * 3600, int(1.5 * H.TF_SECONDS.get(cfg.entry_tf, 300)))


def analyse(job: str, family: str, trades: list[dict], db: Any = None) -> dict:
    from app.core.db import session_factory
    from engine.strategies.registry import apply_filters

    own = db is None
    db = db or session_factory()()
    try:
        mk0 = {t["symbol"]: H.market(db, t["symbol"]) for t in trades}
        unknown = sorted(s for s, m in mk0.items() if m is None)
        mk: dict[str, H.Market] = {s: m for s, m in mk0.items() if m is not None}
        known = [t for t in trades if t["symbol"] in mk]
        intra = [t for t in known if mk[t["symbol"]].intraday]
        daily = [t for t in known if not mk[t["symbol"]].intraday]
        use = intra if len(intra) >= len(daily) else daily
        if not use:
            return {"status": "no_data", "message": "Nema tradeova na tržištima s povijesnim podacima."}
        skipped = unknown + sorted({t["symbol"] for t in known if t not in use})
        # contexts per symbol around the trades (FX: HistData years; crypto: trades ± 60 days; daily: full)
        ctxs: dict[str, Any] = {}
        now = pd.Timestamp.now(tz="UTC")
        syms = sorted({t["symbol"] for t in use})
        for n, sym in enumerate(syms):
            ts = [pd.Timestamp(t["time"], unit="s", tz="UTC") for t in use if t["symbol"] == sym]
            m = mk[sym]
            start = (
                min(ts) - pd.Timedelta(days=60)
                if m.source == "binance"
                else (min(ts) if m.source == "histdata" else None)
            )
            end = (
                min(max(ts) + pd.Timedelta(days=20), now)
                if m.source == "binance"
                else (max(ts) if m.source == "histdata" else None)
            )
            BL._job_set(job, progress=0.03 + 0.12 * n / len(syms), message=f"učitavam povijest {sym}…")
            ctx, msg = context(db, sym, start, end)
            if ctx is None:
                skipped.append(f"{sym} ({msg})")
                continue
            ctxs[sym] = ctx
        use = [t for t in use if t["symbol"] in ctxs]
        if len(use) < 3:
            return {
                "status": "no_data",
                "message": "Premalo tradeova s dostupnim podacima. Preskočeno: " + ", ".join(skipped),
            }
        # trades in context price units (log prices for crypto/stocks)
        ct = []
        for t in use:
            m = mk[t["symbol"]]
            ct.append(
                {
                    **t,
                    "entry": H.to_ctx_price(m, t["entry"]),
                    "stop": H.to_ctx_price(m, t["stop"]),
                    "target": H.to_ctx_price(m, t.get("target")),
                }
            )
        rows = []
        for t in ct:
            f = features(
                ctxs[t["symbol"]],
                mk[t["symbol"]],
                t["time"],
                1 if t["direction"] == "long" else -1,
                t["entry"],
                t["stop"],
                t.get("target"),
            )
            rows.append({"id": t["id"], **f})
        summary = summarize_features(rows)
        filters = BL.learn_filters(rows, ct)
        if use is daily or not mk[use[0]["symbol"]].intraday:
            filters.pop("f_hours", None)
            filters.pop("f_dbias", None)
        markets = [mk[s] for s in ctxs]
        fams = [
            f for f in (list(BL.FAMILIES) if family == "auto" else [family]) if all(compatible(f, m) for m in markets)
        ]
        grid: list[tuple[str, dict]] = []
        for fam in fams:
            spec = BL.FAMILIES[fam]
            opts = options_for(fam, markets[0])
            if "tf" in opts and not opts["tf"]:
                continue
            keys = spec["search"]
            base = {k: v[0] for k, v in opts.items()}
            vals = [[x for x in BL.SEARCH_VALUES.get((fam, k), opts[k]) if x in opts[k]] or opts[k] for k in keys]
            for combo in itertools.product(*vals):
                grid.append((fam, dict(base, **dict(zip(keys, combo, strict=True)))))
        ranked: list[dict[str, Any]] = []
        for n, (fam, params) in enumerate(grid):
            BL._job_set(
                job, progress=0.15 + 0.75 * n / max(len(grid), 1), message=f"isprobavam pravila {n + 1}/{len(grid)}…"
            )
            try:
                cfg = BL.to_config(fam, params)
                cfg_f = BL.to_config(fam, {**params, **filters})
            except ValueError:
                continue
            raw = {s: _signals(c, cfg) for s, c in ctxs.items()}
            for with_f, c in ((False, cfg), (True, cfg_f)):
                if with_f and not filters:
                    continue
                sl = {s: (apply_filters(ctxs[s], c, raw[s]) if with_f else raw[s]) for s in ctxs}
                sigs = {s: [(int(ctxs[s].bars[c.entry_tf].t[x.i]), x.direction) for x in v] for s, v in sl.items()}
                win = _window_s(c)
                hits = [
                    any(
                        sd == (1 if tr["direction"] == "long" else -1) and abs(st - tr["time"]) <= win
                        for st, sd in sigs.get(tr["symbol"], [])
                    )
                    for tr in ct
                ]
                ranked.append(
                    {
                        "family": fam,
                        "params": {**params, **(filters if with_f else {})},
                        "matched": sum(hits),
                        "hits": hits,
                        "signals": sum(len(v) for v in sigs.values()),
                        "filters": with_f,
                    }
                )
        ranked.sort(key=lambda r: (-r["matched"], r["signals"]))
        best = ranked[0] if ranked else None
        stability = _stability(ranked, len(ct))
        nearest: list[dict | None] = [None] * len(ct)
        if best:
            bcfg = BL.to_config(best["family"], best["params"])
            bs = {
                s: [(int(c.bars[bcfg.entry_tf].t[x.i]), x.direction, x) for x in _signals(c, bcfg)]
                for s, c in ctxs.items()
            }
            for k, tr in enumerate(ct):
                cand = [
                    (abs(t_ - tr["time"]), t_, d_, x)
                    for t_, d_, x in bs.get(tr["symbol"], [])
                    if abs(t_ - tr["time"]) <= 5 * 86400
                ]
                if cand:
                    _, t_, d_, x = min(cand, key=lambda z: z[0])
                    m_ = mk[tr["symbol"]]
                    nearest[k] = {
                        "time": t_,
                        "direction": "long" if d_ > 0 else "short",
                        "dt_h": round((t_ - tr["time"]) / 3600, 1),
                        "entry": H.from_ctx_price(m_, x.entry),
                        "stop": H.from_ctx_price(m_, x.stop),
                        "target": H.from_ctx_price(m_, x.target),
                        "tf": bcfg.entry_tf,
                    }
        bt = None
        if best:
            BL._job_set(job, progress=0.93, message="backtest najbolje postavke na razdoblju tradeova…")
            bt = run_on(ctxs, BL.to_config(best["family"], best["params"]), mk)
        per_trade = []
        for k, (t, f, hit) in enumerate(zip(ct, rows, best["hits"] if best else [False] * len(ct), strict=True)):
            missing = []
            if not f["sweep"]:
                missing.append("nema sweepa prije ulaza")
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
                    "timeframe": t.get("timeframe"),
                    "entry": use[k]["entry"],
                    "stop": use[k]["stop"],
                    "target": use[k].get("target"),
                    "nearest": nearest[k],
                }
            )
        kinds = sorted({m.kind for m in markets})
        return {
            "status": "ok",
            "family": best["family"] if best else family,
            "symbols": sorted(ctxs),
            "market": "unutardnevno" if markets[0].intraday else "dnevno",
            "kinds": kinds,
            "skipped": skipped,
            "years": sorted({pd.Timestamp(t["time"], unit="s").year for t in ct}),
            "summary": summary,
            "per_trade": per_trade,
            "best": {k: v for k, v in best.items() if k != "hits"} if best else None,
            "top": [{k: v for k, v in r.items() if k != "hits"} for r in ranked[:5]],
            "backtest": bt,
            "n_configs": len(ranked),
            "stability": stability,
            "filters": filters,
            "strategy": (
                {
                    "family": best["family"],
                    "name": BL.FAMILIES[best["family"]]["name"],
                    "params": best["params"],
                    "symbols": sorted(ctxs),
                    "rules": (rl := BL.rules_text(best["family"], best["params"]) or generic_rules(best)),
                    "code": BL.code_text(
                        best["family"], BL.to_config(best["family"], best["params"]).params, rl, len(ct)
                    ),
                    "match": f"{best['matched']}/{len(ct)}",
                }
                if best
                else None
            ),
            "tags": {
                g: sum(1 for x in ct if g in (x.get("tags") or []))
                for g in sorted({g for x in ct for g in (x.get("tags") or [])})
            },
            "note": "Kod traži postavke strategija koje ponavljaju najviše tvojih tradeova (isti smjer, unutar "
            "±2 h na unutardnevnim, ±1,5 svijeće na dnevnim). Backtest ovdje je samo na razdoblju tvojih tradeova "
            "(in-sample). Spremi strategiju za puni backtest 70/30 i forward test. NEPOTVRĐENO.",
        }
    finally:
        if own:
            db.close()


def generic_rules(best: dict) -> list[str]:
    p = {k: ("bez" if v == "none" else v) for k, v in best["params"].items()}
    fam = best["family"]
    txt = {
        "rsi_rev": f"RSI(14) se vrati iznad {p.get('lo')} (kupnja) / ispod {100 - int(p.get('lo', 30))} (prodaja) "
        f"na {p.get('tf')}; trend filter: {p.get('trend')}; stop 1,5 × ATR; izlaz: {p.get('izlaz')}.",
        "macd_cross": f"MACD(12,26) presiječe signalnu liniju na {p.get('tf')}"
        f"{' (samo na strani nulte linije)' if p.get('zero') else ''}; stop 2 × ATR; izlaz: {p.get('izlaz')}.",
        "ma_cross": f"SMA {p.get('prosjeci')} presjek na {p.get('tf')}; stop 2 × ATR; izlaz: {p.get('izlaz')}.",
        "donchian": f"Zatvaranje iznad/ispod {p.get('n')}-svijećnog kanala na {p.get('tf')}; HTF filter "
        f"{p.get('htf')}; stop 2 × ATR; izlaz: {p.get('izlaz')}.",
        "bollinger": f"Zatvaranje izvan Bollinger pojasa ({p.get('z')} σ, 20) na {p.get('tf')} → povratak prema "
        f"sredini; izlaz: {p.get('izlaz')}.",
    }
    out = [txt.get(fam, BL.FAMILIES[fam]["name"])]
    if p.get("f_min_rr"):
        out.append(f"Samo ako je cilj barem 1:{p['f_min_rr']} (kao tvoji tradeovi).")
    return out


# ------------------------------------------------------------------ backtests
def _trades(ctx, cfg, sym: str, m: H.Market, raw: list | None = None) -> list[dict]:
    from engine.simulator import simulate

    b = ctx.bars[cfg.entry_tf]
    trades, _ = simulate(b, _signals(ctx, cfg), ctx.cost)
    if raw is not None:
        raw.extend(trades)
    return [
        {
            "symbol": sym,
            "direction": "long" if t.direction > 0 else "short",
            "time": int(b.t[t.signal.i]),
            "exit_time": int(b.t[t.exit_i]),
            "entry": H.from_ctx_price(m, t.entry_fill),
            "stop": H.from_ctx_price(m, t.signal.stop),
            "target": H.from_ctx_price(m, t.signal.target),
            "r": round(float(t.r), 3),
            "exit_reason": t.exit_reason,
        }
        for t in trades
    ]


def _stats(rs: list[float]) -> dict:
    from engine.stats import summarize

    s = summarize(np.array(rs, float), with_ci=False)
    s.pop("ci", None)
    s["sd_r"] = float(np.std(rs, ddof=1)) if len(rs) >= 2 else None
    return s


def run_on(ctxs: dict, cfg, mk: dict) -> dict:
    """In-sample backtest on given contexts (analysis screen)."""
    tr: list[dict] = []
    for sym, ctx in ctxs.items():
        tr += _trades(ctx, cfg, sym, mk[sym])
    tr.sort(key=lambda x: x["time"])
    rs = [x["r"] for x in tr]
    spans = [(c.bars[cfg.entry_tf].t[0], c.bars[cfg.entry_tf].t[-1]) for c in ctxs.values()]
    weeks = max((max(b for _, b in spans) - min(a for a, _ in spans)) / (7 * 86400), 1.0) if spans else 1.0
    return {
        "pooled": _stats(rs),
        "trades_per_week": round(len(rs) / weeks, 2),
        "equity": np.cumsum(rs).round(3).tolist()[-400:],
        "cells": {s: _stats([x["r"] for x in tr if x["symbol"] == s]) for s in ctxs},
        "validated": False,
        "note": "In-sample na razdoblju tvojih tradeova. NEPOTVRĐENO.",
    }


def backtest(db: Any, family: str, params: dict, symbols: list[str], progress=None) -> dict:
    """Full-history backtest with a chronological 70/30 split. `params` are engine params (StrategyConfig)."""
    from engine.strategies.registry import StrategyConfig

    cfg = StrategyConfig(family, dict(params))
    now = pd.Timestamp.now(tz="UTC")
    tr: list[dict] = []
    span: list[tuple[int, int]] = []
    sources: dict[str, str] = {}
    raw: dict[str, tuple] = {}
    for n, sym in enumerate(symbols):
        m = H.market(db, sym)
        if m is None:
            sources[sym] = "nepoznat simbol"
            continue

        def prog(x: float, msg: str, n=n) -> None:
            if progress:
                progress((n + x) / max(len(symbols), 1) * 0.9, msg)

        if progress:
            progress(n / max(len(symbols), 1) * 0.9, f"učitavam povijest {sym}…")
        start = now - pd.Timedelta(days=CRYPTO_BT_DAYS) if m.source == "binance" else None
        ctx, msg = context(db, sym, start, now if m.source == "binance" else None, prog)
        sources[sym] = msg
        if ctx is None or cfg.entry_tf not in ctx.bars:
            continue
        b = ctx.bars[cfg.entry_tf]
        span.append((int(b.t[0]), int(b.t[-1])))
        rt: list = []
        tr += _trades(ctx, cfg, sym, m, rt)
        raw[sym] = (b, rt, ctx.cost)
    if not span:
        return {"status": "no_data", "message": "nema podataka", "sources": sources}
    t0, t1 = min(a for a, _ in span), max(b for _, b in span)
    cut = int(t0 + TRAIN_SHARE * (t1 - t0))
    tr.sort(key=lambda x: x["time"])
    is_r = [x["r"] for x in tr if x["time"] < cut]
    oos_r = [x["r"] for x in tr if x["time"] >= cut]
    st_is, st_oos, st_all = _stats(is_r), _stats(oos_r), _stats(is_r + oos_r)
    flags = []
    for name, st in (("in-sample", st_is), ("out-of-sample", st_oos)):
        if st["n"] >= MIN_N and ((st.get("pf") or 0) > 2 or (st.get("win") or 0) > 0.7):
            flags.append(f"{name}: PF {st.get('pf') or 0:.2f}, win {(st.get('win') or 0) * 100:.0f} % — {SUSPICIOUS}")
    passes = st_oos["n"] >= MIN_N and (st_oos["mean_r"] or 0) > 0 and st_oos["p"] < 0.05
    if progress:
        progress(0.92, "kontrole: suprotni smjer i nasumično vrijeme…")
    controls = oos_controls(raw, cut)
    eq = np.cumsum([x["r"] for x in tr]).round(3)
    step = max(1, len(eq) // 400)
    weeks = max((t1 - t0) / (7 * 86400), 1.0)
    return {
        "status": "ok",
        "symbols": symbols,
        "sources": sources,
        "period": [t0, t1],
        "cut": cut,
        "in_sample": st_is,
        "out_of_sample": st_oos,
        "all": st_all,
        "per_symbol": {s: _stats([x["r"] for x in tr if x["symbol"] == s]) for s in symbols},
        "equity": [{"t": int(tr[i]["time"]), "r": float(eq[i])} for i in range(0, len(eq), step)],
        "trades_per_week": round(len(tr) / weeks, 2),
        "trades": tr[-200:],
        "oos_pass": passes,
        "verdict": (
            "OOS prolazi (n ≥ 30, Ø R > 0, p < 0,05) — i dalje NEPOTVRĐENO dok forward test ne prođe."
            if passes
            else "OOS ne prolazi kriterije (n ≥ 30, Ø R > 0, p < 0,05). Može se forward testirati, ali bez dokaza."
        ),
        "suspicious": flags,
        "controls": controls,
        "validated": False,
        "note": "Prvih 70 % vremena = in-sample (na tome je strategija izabrana), zadnjih 30 % = out-of-sample. "
        "S troškovima (spread + slippage). NEPOTVRĐENO.",
    }


def oos_controls(raw: dict[str, tuple], cut: int) -> dict:
    """Out-of-sample trades against (1) the same trades in the opposite direction and (2) random entry times."""
    from app.services import controls as C

    real: list[float] = []
    mir: list[float | None] = []
    groups = []
    for b, trades, cost in raw.values():
        oos = [t for t in trades if int(b.t[t.signal.i]) >= cut]
        for t in oos:
            real.append(float(t.r))
            mir.append(C.run_one(b, C.mirror(b, t.signal, t.fill_i), cost))
        groups.append((b, oos, cost, int(np.searchsorted(b.t, cut)), len(b)))
    m = C.paired(real, mir)
    rnd = C.random_time(groups)
    better = [x for x in (m.get("p"), rnd.get("p")) if x is not None]
    return {
        "mirror": m,
        "random_time": rnd,
        "beats_chance": bool(better) and all(x < 0.05 for x in better),
        "note": "Suprotni smjer: isti ulaz, isti stop i cilj, obrnut smjer. Nasumično vrijeme: isti broj tradeova, "
        "isti smjer i rizik, ulaz u nasumičnoj svijeći razdoblja (30 ponavljanja). p < 0,05 = bolje od slučaja.",
    }


def _stability(ranked: list[dict], n: int, boots: int = 300, seed: int = 11) -> dict:
    """How sure is the choice? Resample the user's trades with replacement and pick the best settings again.
    With few trades the winner changes often: that is the honest uncertainty of building from ~10 trades."""
    if not ranked or n < 2:
        return {"n_trades": n, "same_config": None, "same_family": None}
    hits = np.array([r["hits"] for r in ranked], dtype=float)  # configs × trades
    sig = np.array([r["signals"] for r in ranked], dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(boots, n))
    counts = hits[:, idx].sum(axis=2)  # configs × boots
    score = counts - sig[:, None] / (sig.max() + 1.0)  # most matches first, fewer extra signals breaks ties
    win = score.argmax(axis=0)
    same_cfg = float(np.mean(win == 0))
    fam0 = ranked[0]["family"]
    same_fam = float(np.mean([ranked[w]["family"] == fam0 for w in win]))
    rate = ranked[0]["matched"] / n
    z = 1.96
    den = 1 + z * z / n
    centre = (rate + z * z / (2 * n)) / den
    half = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / den
    if n < 10:
        advice = "Premalo tradeova: izbor je vrlo nesiguran. Odradi barem 10, bolje 20–30."
    elif rate < 0.5:
        advice = (
            f"Postavke ponavljaju samo {rate * 100:.0f} % tvojih tradeova: tvoje pravilo vjerojatno nije među "
            "postojećim parametrima. Izvezi tradeove za novi kod."
        )
    elif same_cfg < 0.5:
        advice = (
            "Izbor postavki nije stabilan: s malo drukčijim tradeovima pobijedila bi druga postavka. "
            "Dodaj još tradeova."
        )
    else:
        advice = "Izbor je razmjerno stabilan za ovaj broj tradeova (i dalje NEPOTVRĐENO)."
    return {
        "n_trades": n,
        "same_config": round(same_cfg, 2),
        "same_family": round(same_fam, 2),
        "match_rate": round(rate, 2),
        "match_ci": [round(max(0.0, centre - half), 2), round(min(1.0, centre + half), 2)],
        "advice": advice,
    }
