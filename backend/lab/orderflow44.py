"""Round 44: order flow research (pre-registered in docs/EXPERIMENTS.md).

Real order flow only where it exists for free: Binance BTCUSDT / ETHUSDT 1-minute candles carry the taker-buy
volume (aggressive buyers), so delta, CVD, VWAP and volume profile are real; the footprint is an ESTIMATE (each
1-minute candle's volume at its close price). FX, gold and indices (HistData M1) have no volume, so only the
price models A' (sweep + MSS) and C' (FVG + BOS) run there. Order book history does not exist (model E is live only).

    PYTHONPATH=. python -m lab.orderflow44
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.donchian_ref import metrics

OUT = Path(__file__).resolve().parent / "output" / "orderflow44"
CRYPTO = ["BTCUSDT", "ETHUSDT"]
PRICE_ONLY = {
    "EURUSD": ("EURUSD", "EURUSD", 0.0001),
    "GBPUSD": ("GBPUSD", "GBPUSD", 0.0001),
    "XAUUSD": ("XAUUSD", "XAUUSD", 0.0002),
    "NAS100": ("NSXUSD", "US100", 0.0002),
    "US500": ("SPXUSD", "US500", 0.0002),
}
NO_DATA = {
    "USDJPY": "HistData USDJPY nije preuzet",
    "US30": "nema besplatnih podataka",
    "Open interest": "Binance futures daje samo zadnjih 30 dana",
    "Order book (E)": "povijest ne postoji, samo uživo",
}
SPLITS = {
    "crypto": ("2023-01-01", "2024-07-01", "2025-01-01", "2026-12-01"),
    "price": ("2022-01-01", "2024-01-01", "2025-01-01", "2026-01-01"),
}
TPS = (1.5, 2.0, 3.0)
MAX_BARS = 32
CRYPTO_COST = 0.0018
K_TESTS = 17
ALPHA = 0.05 / K_TESTS
RISK = 0.005
MODELS_FLOW = ["A", "B", "C", "D", "A+B", "A+C", "B+D"]
MODELS_PRICE = ["A'", "C'"]
DESCR = {
    "A": "CVD divergencija + sweep likvidnosti",
    "B": "Apsorpcija + Market Structure Shift",
    "C": "Footprint imbalance + FVG retest",
    "D": "VWAP + volume profile (POC) + delta",
    "A+B": "A i B isti smjer unutar 4 svijeće",
    "A+C": "A i C isti smjer unutar 4 svijeće",
    "B+D": "B i D isti smjer unutar 4 svijeće",
    "A'": "Sweep + MSS (bez volumena)",
    "C'": "FVG retest + BOS (bez volumena)",
}


# ------------------------------------------------------------------ features
def load_crypto_m1(sym: str) -> pd.DataFrame:
    parts = [pd.read_pickle(f) for f in sorted(OUT.glob(f"{sym}_M1_*.pkl"))]
    if not parts:
        raise FileNotFoundError(f"{sym} M1 nije preuzet")
    df = pd.concat(parts).sort_index()
    return df[~df.index.duplicated()]


def m15_from_m1(m1: pd.DataFrame) -> pd.DataFrame:
    g = m1.resample("15min", label="left", closed="left")
    out = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    if "volume" in m1:
        out["volume"] = g["volume"].sum()
        out["buy"] = g["taker_buy"].sum()
    return out.dropna(subset=["close"])


def stacked_imbalance(m1: pd.DataFrame, step: float = 0.0005, ratio: float = 3.0) -> pd.DataFrame:
    """ESTIMATED footprint per M15 bar: 1-min volume at its close, price steps of `step`; longest run of adjacent
    steps where buy >= ratio x sell (and the mirror for sell)."""
    b = (
        pd.DataFrame(
            {
                "bar": m1.index.floor("15min"),
                "lvl": np.floor(np.log(m1["close"].to_numpy()) / math.log(1 + step)).astype(np.int64),
                "buy": m1["taker_buy"].to_numpy(),
                "sell": (m1["volume"] - m1["taker_buy"]).to_numpy(),
            }
        )
        .groupby(["bar", "lvl"], sort=True)[["buy", "sell"]]
        .sum()
        .reset_index()
    )
    res = {}
    for side, a, c in (("buy_run", "buy", "sell"), ("sell_run", "sell", "buy")):
        imb = (b[a] >= ratio * b[c]) & (b[a] > 0)
        new = (
            (~imb)
            | (b["bar"] != b["bar"].shift())
            | (b["lvl"] != b["lvl"].shift() + 1)
            | (~imb.shift(fill_value=False))
        )
        run_id = new.cumsum()
        runs = imb.groupby(run_id).transform("sum").where(imb, 0)
        res[side] = runs.groupby(b["bar"]).max()
    return pd.DataFrame(res)


def day_profile(m1: pd.DataFrame, step: float = 0.001) -> pd.DataFrame:
    """Previous UTC day's POC / VAH / VAL (70 % of volume, highest-volume steps first), shifted to the next day."""
    d = (
        pd.DataFrame(
            {
                "day": m1.index.floor("D"),
                "lvl": np.floor(np.log(m1["close"].to_numpy()) / math.log(1 + step)).astype(np.int64),
                "v": m1["volume"].to_numpy(),
            }
        )
        .groupby(["day", "lvl"])["v"]
        .sum()
        .reset_index()
    )
    rows = []
    for day, g in d.groupby("day"):
        g = g.sort_values("v", ascending=False)
        keep = g[g["v"].cumsum() <= 0.7 * g["v"].sum() + g["v"].iloc[0]]
        px = lambda lv: float((1 + step) ** (lv + 0.5))  # noqa: E731
        rows.append(
            {
                "day": day + pd.Timedelta(days=1),
                "poc": px(g["lvl"].iloc[0]),
                "vah": px(keep["lvl"].max()),
                "val": px(keep["lvl"].min()),
            }
        )
    return pd.DataFrame(rows).set_index("day")


def features(m1: pd.DataFrame, flow: bool) -> pd.DataFrame:
    df = m15_from_m1(m1)
    h, lo, c, o = (df[k].to_numpy(float) for k in ("high", "low", "close", "open"))
    n = len(df)
    prev = np.r_[c[0], c[:-1]]
    tr = np.maximum.reduce([h - lo, np.abs(h - prev), np.abs(lo - prev)])
    df["atr"] = pd.Series(tr).rolling(14, min_periods=14).mean().to_numpy()
    df["lo24"] = pd.Series(lo).rolling(24).min().shift(1).to_numpy()
    df["hi24"] = pd.Series(h).rolling(24).max().shift(1).to_numpy()
    df["lo24_at"] = pd.Series(lo).rolling(24).apply(np.argmin, raw=True).shift(1).to_numpy()  # offset in window
    df["hi24_at"] = pd.Series(h).rolling(24).apply(np.argmax, raw=True).shift(1).to_numpy()
    # fractal swings, confirmed 3 bars later (causal)
    sh, sl = np.full(n, np.nan), np.full(n, np.nan)
    last_h = last_l = np.nan
    for i in range(n):
        j = i - 3
        if j >= 3 and h[j] > h[j - 3 : j].max() and h[j] > h[j + 1 : i + 1].max():
            last_h = h[j]
        if j >= 3 and lo[j] < lo[j - 3 : j].min() and lo[j] < lo[j + 1 : i + 1].min():
            last_l = lo[j]
        sh[i], sl[i] = last_h, last_l
    df["swing_h"], df["swing_l"] = sh, sl
    # FVG: most recent bullish / bearish gap formed in the last 8 bars (zone bottom/top)
    fb_lo, fb_hi, fs_lo, fs_hi = (np.full(n, np.nan) for _ in range(4))
    for i in range(2, n):
        for k in range(i, max(1, i - 8), -1):
            if np.isnan(fb_lo[i]) and lo[k] > h[k - 2]:
                fb_lo[i], fb_hi[i] = h[k - 2], lo[k]
            if np.isnan(fs_lo[i]) and h[k] < lo[k - 2]:
                fs_lo[i], fs_hi[i] = h[k], lo[k - 2]
    # shift by one bar: the gap must exist before the retest bar
    df["fvg_b_lo"], df["fvg_b_hi"] = np.r_[np.nan, fb_lo[:-1]], np.r_[np.nan, fb_hi[:-1]]
    df["fvg_s_lo"], df["fvg_s_hi"] = np.r_[np.nan, fs_lo[:-1]], np.r_[np.nan, fs_hi[:-1]]
    if flow:
        delta = (2 * df["buy"] - df["volume"]).to_numpy()
        df["delta"] = delta
        df["cd"] = (
            pd.Series(delta, index=df.index).groupby(df.index.floor("D")).cumsum().to_numpy()
        )  # CVD from 00:00 UTC
        mu = pd.Series(delta).rolling(96).mean().shift(1)
        sd = pd.Series(delta).rolling(96).std().shift(1)
        df["dz"] = ((pd.Series(delta) - mu) / sd).to_numpy()
        tp = (m1["high"] + m1["low"] + m1["close"]) / 3
        day = m1.index.floor("D")
        vw = (tp * m1["volume"]).groupby(day).cumsum() / m1["volume"].groupby(day).cumsum()
        df["vwap"] = vw.resample("15min", label="left", closed="left").last().reindex(df.index).to_numpy()
        prof = day_profile(m1)
        df = df.join(prof.reindex(df.index.floor("D")).set_axis(df.index), how="left")
        df = df.join(stacked_imbalance(m1), how="left")
    from lab.spec5.common import adx

    df["adx"] = adx(h, lo, c)
    return df


# ------------------------------------------------------------------ models
def model_signals(df: pd.DataFrame, model: str) -> list[tuple[int, int, float]]:
    """(bar index, side, stop) for every bar where `model` fires (signal on the close of that bar)."""
    h, lo, c, o, atr = (df[k].to_numpy(float) for k in ("high", "low", "close", "open", "atr"))
    n = len(df)
    out: list[tuple[int, int, float]] = []
    if "+" in model:
        a, b = model.split("+")
        sa = {(i, s): st for i, s, st in model_signals(df, a)}
        sb = model_signals(df, b)
        for i, s, st in sb:
            if any((j, s) in sa for j in range(i - 3, i + 1)):
                out.append((i, s, st))
        sbs = {(i, s) for i, s, _ in sb}
        for (i, s), st in sa.items():
            if any((j, s) in sbs for j in range(i - 3, i)) and (i, s) not in sbs:
                out.append((i, s, st))
        return sorted(out)
    g = {k: df[k].to_numpy(float) for k in df.columns if df[k].dtype.kind in "fi"}
    for i in range(100, n):
        if not np.isfinite(atr[i]):
            continue
        for s in (1, -1):
            stop = None
            sweep = (
                (lo[i] < g["lo24"][i] and c[i] > g["lo24"][i])
                if s > 0
                else (h[i] > g["hi24"][i] and c[i] < g["hi24"][i])
            )
            if model == "A" and sweep:
                at = int(i - 24 + (g["lo24_at"][i] if s > 0 else g["hi24_at"][i]))
                div = g["cd"][i] > g["cd"][at] if s > 0 else g["cd"][i] < g["cd"][at]
                if div:
                    stop = (lo[i] - 0.1 * atr[i]) if s > 0 else (h[i] + 0.1 * atr[i])
            elif model in ("B", "A'"):
                key = "swing_h" if s > 0 else "swing_l"
                mss = (
                    (c[i] > g[key][i] and c[i - 1] <= g[key][i - 1])
                    if s > 0
                    else (c[i] < g[key][i] and c[i - 1] >= g[key][i - 1])
                )
                if not mss:
                    continue
                for j in range(i, i - 4, -1):
                    if model == "B":
                        hit = (g["dz"][j] < -2 and c[j] > o[j]) if s > 0 else (g["dz"][j] > 2 and c[j] < o[j])
                    else:
                        hit = (
                            (lo[j] < g["lo24"][j] and c[j] > g["lo24"][j])
                            if s > 0
                            else (h[j] > g["hi24"][j] and c[j] < g["hi24"][j])
                        )
                    if hit:
                        stop = lo[j] if s > 0 else h[j]
                        break
            elif model in ("C", "C'"):
                zlo, zhi = (g["fvg_b_lo"][i], g["fvg_b_hi"][i]) if s > 0 else (g["fvg_s_lo"][i], g["fvg_s_hi"][i])
                if not (np.isfinite(zlo) and lo[i] <= zhi and h[i] >= zlo):
                    continue
                if model == "C":
                    ok = (
                        (g["buy_run"][i] >= 2 and g["delta"][i] > 0)
                        if s > 0
                        else (g["sell_run"][i] >= 2 and g["delta"][i] < 0)
                    )
                else:  # BOS: a close beyond the last swing high within the last 16 bars (bearish mirrored)
                    key = "swing_h" if s > 0 else "swing_l"
                    ok = any((c[j] > g[key][j]) if s > 0 else (c[j] < g[key][j]) for j in range(i - 15, i + 1))
                if ok:
                    stop = zlo if s > 0 else zhi
            elif model == "D":
                cross = (
                    (c[i] > g["vwap"][i] and c[i - 1] <= g["vwap"][i - 1])
                    if s > 0
                    else (c[i] < g["vwap"][i] and c[i - 1] >= g["vwap"][i - 1])
                )
                if (
                    cross
                    and np.isfinite(g["poc"][i])
                    and ((c[i] > g["poc"][i] and g["dz"][i] > 1) if s > 0 else (c[i] < g["poc"][i] and g["dz"][i] < -1))
                ):
                    stop = c[i] - s * 1.5 * atr[i]
            if stop is not None and (c[i] - stop) * s > 0:
                out.append((i, s, float(stop)))
    return out


# ------------------------------------------------------------------ trades and portfolio rules
def outcome(df: pd.DataFrame, i: int, s: int, stop: float, tp_r: float, cost_fn) -> dict[str, Any] | None:  # noqa: ANN001
    o, h, lo, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    e = i + 1
    if e >= len(df):
        return None
    entry = o[e]
    risk = (entry - stop) * s
    if risk <= 0:
        return None
    tp = entry + s * tp_r * risk
    last = min(e + MAX_BARS - 1, len(df) - 1)
    px, j, why = c[last], last, "vrijeme"
    for j in range(e, last + 1):
        if (lo[j] <= stop) if s > 0 else (h[j] >= stop):
            px, why = (min(stop, o[j]) if s > 0 else max(stop, o[j])), "SL"
            break
        if (h[j] >= tp) if s > 0 else (lo[j] <= tp):
            px, why = (max(tp, o[j]) if s > 0 else min(tp, o[j])), "TP"
            break
    idx = df.index
    cost = cost_fn(entry, (idx[j].normalize() - idx[e].normalize()).days)
    return {
        "signal": idx[i],
        "open": idx[e],
        "close": idx[j],
        "side": "long" if s > 0 else "short",
        "r": float(((px - entry) * s - cost) / risk),
        "gross_r": float((px - entry) * s / risk),
        "why": why,
        "risk_pct": float(risk / entry),
        "end_i": j,
    }


def simulate(cands: list[dict[str, Any]], session: bool, news: list[pd.Timestamp]) -> list[dict[str, Any]]:
    """Pre-registered account rules over all markets in time order."""
    cands = sorted(cands, key=lambda t: t["signal"])
    busy: dict[str, pd.Timestamp] = {}
    per_day: dict[tuple[str, Any], int] = {}
    day_r: dict[Any, float] = {}
    taken: list[dict[str, Any]] = []
    eq, peak, paused_month = 1.0, 1.0, None
    news_arr = np.array(sorted(pd.Timestamp(x).tz_convert(None).to_datetime64() for x in news)) if news else None
    for t in cands:
        m, ts = t["market"], t["signal"]
        day = ts.normalize()
        if busy.get(m) is not None and ts < busy[m]:
            continue
        if session and not 7 <= ts.hour < 20:
            continue
        if news_arr is not None:
            k = np.searchsorted(news_arr, np.datetime64(ts.tz_convert(None)))
            near = [news_arr[x] for x in (k - 1, k) if 0 <= x < len(news_arr)]
            if any(abs((np.datetime64(ts.tz_convert(None)) - x) / np.timedelta64(1, "m")) <= 30 for x in near):
                continue
        if per_day.get((m, day), 0) >= 2 or day_r.get(day, 0.0) <= -2.0:
            continue
        if paused_month is not None and (ts.year, ts.month) == paused_month:
            continue
        if any(
            x["market"] != m and x["side"] == t["side"] and abs((ts - x["signal"]).total_seconds()) <= 3600
            for x in taken[-4:]
        ):
            continue  # correlation filter (BTC and ETH the same way within an hour)
        taken.append(t)
        busy[m] = t["close"]
        per_day[(m, day)] = per_day.get((m, day), 0) + 1
        day_r[day] = day_r.get(day, 0.0) + t["r"]
        eq *= 1 + RISK * t["r"]
        peak = max(peak, eq)
        if eq < 0.9 * peak:
            paused_month = (ts.year, ts.month)
            peak = eq
    return taken


def regimes(trades: list[dict[str, Any]]) -> dict[str, Any]:
    if not trades:
        return {}
    t = pd.DataFrame(trades)
    out: dict[str, Any] = {}
    if "vol_q" in t:
        out["volatilnost"] = {str(k): {"n": int(len(g)), "mean_r": float(g.r.mean())} for k, g in t.groupby("vol_q")}
    if "adx" in t:
        out["trend"] = {
            ("trend (ADX>25)" if k else "raspon"): {"n": int(len(g)), "mean_r": float(g.r.mean())}
            for k, g in t.groupby(t["adx"] > 25)
        }
    sess = pd.cut(
        pd.to_datetime(t["signal"]).dt.hour, [-1, 6, 12, 19, 23], labels=["Azija", "London", "New York", "kasno"]
    )
    out["sesija"] = {str(k): {"n": int(len(g)), "mean_r": float(g.r.mean())} for k, g in t.groupby(sess, observed=True)}
    return out


def evaluate(
    group: str, frames: dict[str, pd.DataFrame], models: list[str], cost_fns: dict[str, Any], news: list[pd.Timestamp]
) -> dict[str, Any]:
    a, b, cut, end = (pd.Timestamp(x, tz="UTC") for x in SPLITS[group])
    res: dict[str, Any] = {}
    for model in models:
        by_tp: dict[float, list[dict[str, Any]]] = {}
        raw = {m: model_signals(df, model) for m, df in frames.items()}
        for tp in TPS:
            cands = []
            for m, df in frames.items():
                vol_cut = np.nanpercentile((df["atr"] / df["close"])[(df.index >= a) & (df.index < b)], [33, 67])
                for i, s, st in raw[m]:
                    t = outcome(df, i, s, st, tp, cost_fns[m])
                    if t:
                        vq = df["atr"].iloc[i] / df["close"].iloc[i]
                        t.update(
                            market=m,
                            adx=float(df["adx"].iloc[i]) if np.isfinite(df["adx"].iloc[i]) else 0.0,
                            vol_q="niska" if vq < vol_cut[0] else "srednja" if vq < vol_cut[1] else "visoka",
                        )
                        cands.append(t)
            by_tp[tp] = simulate(cands, session=(group == "price"), news=news)
        part = lambda tr, x, y: [t for t in tr if x <= t["signal"] < y]  # noqa: E731
        is_mean = {
            tp: (np.mean([t["r"] for t in part(tr, a, b)]) if part(tr, a, b) else -9.0) for tp, tr in by_tp.items()
        }
        tp = max(is_mean, key=lambda k: is_mean[k])
        tr = by_tp[tp]
        ins, val, oos = part(tr, a, b), part(tr, b, cut), part(tr, cut, end)
        mo = metrics([_ser(t) for t in oos], RISK) if oos else {"n": 0}
        mi = metrics([_ser(t) for t in ins], RISK) if ins else {"n": 0}
        mv = metrics([_ser(t) for t in val], RISK) if val else {"n": 0}
        for mm in (mo, mi, mv):
            mm.pop("months", None) if mm is not mo else None
        n_min = 100 if group == "crypto" else 50
        ok = (
            (mv.get("mean_r") or -1) > 0
            and mo.get("n", 0) >= n_min
            and (mo.get("mean_r") or -1) > 0
            and (mo.get("p") or 1) < ALPHA
            and (mo.get("without_top5_mean_r") or -1) > 0
            and mo.get("mc_total_r_p05", -1) > 0
            and (mo.get("months_positive") or 0) >= 0.55
        )
        sus = (mo.get("pf") or 0) > 2 or (mo.get("win") or 0) > 0.7
        gross = float(np.mean([t["gross_r"] for t in oos])) if oos else None
        wf = {}
        for q, g in (
            pd.DataFrame(oos).groupby(pd.to_datetime(pd.DataFrame(oos)["signal"]).dt.to_period("Q").astype(str))
            if oos
            else []
        ):
            wf[q] = {"n": int(len(g)), "mean_r": float(g.r.mean())}
        res[model] = {
            "text": DESCR[model],
            "tp_r": tp,
            "is_mean_by_tp": {str(k): float(v) for k, v in is_mean.items()},
            "in_sample": mi,
            "validation": mv,
            "oos": mo,
            "oos_gross_mean_r": gross,
            "median_stop_pct": float(np.median([t["risk_pct"] for t in oos]) * 100) if oos else None,
            "regimes_oos": regimes(oos),
            "oos_by_quarter": wf,
            "passes": bool(ok and not sus),
            "suspicious": bool(ok and sus),
            "trades_oos": [_ser(t) | {"market": t["market"], "why": t["why"]} for t in oos][:400],
        }
        print(
            group,
            model,
            "tp",
            tp,
            "IS",
            mi.get("n"),
            round(mi.get("mean_r") or 0, 3),
            "VAL",
            mv.get("n"),
            round(mv.get("mean_r") or 0, 3),
            "OOS",
            mo.get("n"),
            round(mo.get("mean_r") or 0, 3),
            "p",
            mo.get("p"),
            "gross",
            gross and round(gross, 3),
            "pass",
            ok and not sus,
            flush=True,
        )
    return res


def _ser(t: dict[str, Any]) -> dict[str, Any]:
    return {
        "signal": str(t["signal"]),
        "open": str(t["open"]),
        "close": str(t["close"]),
        "side": t["side"],
        "r": t["r"],
    }


def news_times() -> list[pd.Timestamp]:
    try:
        from lab.fundamental import load_dates

        ev = load_dates()["events"]
        return sorted(pd.Timestamp(x) for e in ev.values() for x in e.get("times", []))
    except (FileNotFoundError, KeyError):
        return []


def run() -> dict[str, Any]:
    from lab.spec5.common import cost_price

    news = news_times()
    out: dict[str, Any] = {
        "no_data": NO_DATA,
        "alpha": ALPHA,
        "k_tests": K_TESTS,
        "news_events": len(news),
        "groups": {},
        "sources": {
            "BTCUSDT, ETHUSDT": (
                "Binance javne 1-min svijeće, taker buy volumen (stvarni); footprint je procjena (1 min)."
            ),
            "EURUSD, GBPUSD, XAUUSD, NAS100, US500": "HistData M1, bez volumena: samo cjenovni modeli.",
        },
    }
    fr = {s: features(load_crypto_m1(s), flow=True) for s in CRYPTO}
    out["groups"]["crypto"] = evaluate(
        "crypto", fr, MODELS_FLOW, {s: (lambda e, nights: CRYPTO_COST * e) for s in CRYPTO}, news
    )
    from engine.data import load_m1

    pf, costs = {}, {}
    for name, (hd, key, swap) in PRICE_ONLY.items():
        pf[name] = features(load_m1(hd, [2022, 2023, 2024, 2025])[["open", "high", "low", "close"]], flow=False)
        costs[name] = (lambda k, sw: lambda e, nights: cost_price(k, e) + sw * e * nights)(key, swap)
    out["groups"]["price"] = evaluate("price", pf, MODELS_PRICE, costs, news)
    out["passed"] = [f"{g}:{m}" for g, ms in out["groups"].items() for m, v in ms.items() if v["passes"]]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(out, default=str))
    return out


if __name__ == "__main__":
    r = run()
    print("prošlo:", r["passed"] or "ništa")
