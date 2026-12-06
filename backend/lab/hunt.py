"""Round 38: strategy hunt (RD-Agent style loop): ideas in a fixed grammar, train/valid/test, Bonferroni budget.

An idea is data, never code: a dict validated by ``validate`` and interpreted by ``signals``. The same engine runs the
backtest, the live paper tracking and the freqtrade export, so what is tracked is exactly what was tested.
Pre-registered in docs/EXPERIMENTS.md (Krug 38).
"""

from __future__ import annotations

import json
import random
import time
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

COST = 0.0018  # round trip, fraction of price (spec5 crypto)
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
TRAIN_END = pd.Timestamp("2024-01-01", tz="UTC")
VALID_END = pd.Timestamp("2025-01-01", tz="UTC")
TEST_END = pd.Timestamp("2026-12-01", tz="UTC")

# condition kind -> parameter ranges (inclusive). Long side; the short side is mirrored.
CONDITIONS: dict[str, dict[str, tuple[float, float]]] = {
    "breakout": {"n": (10, 100)},  # close > highest high of the previous n bars
    "ema_trend": {"fast": (5, 50), "slow": (20, 200)},  # EMA fast > EMA slow
    "rsi_below": {"n": (2, 21), "level": (10, 45)},  # RSI < level (buy weakness)
    "rsi_above": {"n": (2, 21), "level": (55, 90)},  # RSI > level (buy strength)
    "momentum": {"n": (3, 60), "pct": (0.0, 30.0)},  # close / close[n] - 1 > pct %
    "squeeze": {"n": (50, 200), "pctile": (5, 40)},  # ATR% below its pctile over n bars
    "pullback": {"n": (10, 100)},  # close < EMA(n)
    "taker_delta": {"n": (12, 200), "z": (0.5, 3.0)},  # taker buy-sell delta z-score > z
}
BASE_KINDS = list(CONDITIONS)
# round 41: ICT / SMC / Quarterly Theory / seasonality conditions (H1)
ICT_CONDITIONS: dict[str, dict[str, tuple[float, float]]] = {
    "fvg_retest": {"k": (3, 24)},  # price back inside a bullish FVG formed in the last k bars
    "sweep": {"n": (6, 72)},  # low below the lowest low of the previous n bars, close back above it
    "asia_sweep": {},  # 07-16 UTC: Asian range (00-06 UTC) low taken, close back above it
    "bos": {"n": (2, 10)},  # fresh close above the last confirmed fractal swing high (n bars each side)
    "killzone": {"z": (0, 1)},  # 0 = London 07-10 UTC, 1 = New York 13-16 UTC
    "qt_quarter": {"q": (1, 4)},  # Quarterly Theory daily quarter (6 h from 22:00 UTC)
    "true_open": {},  # close below the daily true open (open of the 04:00 UTC bar)
    "discount": {"p": (10, 50)},  # close in the lower p % of the previous day's range
    "hour": {"h": (0, 23)},  # bar hour (UTC)
    "weekday": {"d": (0, 6)},  # 0 = Monday
}
CONDITIONS.update(ICT_CONDITIONS)
ICT_KINDS = list(ICT_CONDITIONS)
INT_PARAMS = {"n", "fast", "slow", "pctile", "k", "z", "q", "p", "h", "d"}
FAMILIES: dict[str, dict[str, Any]] = {
    "base": {"tfs": ("H4", "D"), "kinds": BASE_KINDS, "min": (30, 15, 30), "max_bars": 60},
    "ict": {"tfs": ("H1",), "kinds": BASE_KINDS + ICT_KINDS, "min": (200, 100, 200), "max_bars": 48},
}
DESCR = {
    "breakout": "zatvaranje iznad najvišeg high-a zadnjih {n} svijeća",
    "ema_trend": "EMA{fast} iznad EMA{slow}",
    "rsi_below": "RSI({n}) ispod {level}",
    "rsi_above": "RSI({n}) iznad {level}",
    "momentum": "rast zadnjih {n} svijeća veći od {pct} %",
    "squeeze": "volatilnost (ATR %) ispod {pctile}. percentila zadnjih {n} svijeća",
    "pullback": "zatvaranje ispod EMA{n}",
    "taker_delta": "taker delta z-score (n {n}) iznad {z}",
    "fvg_retest": "povratak u bikovski FVG iz zadnjih {k} svijeća",
    "sweep": "sweep najnižeg low-a zadnjih {n} svijeća i zatvaranje natrag",
    "asia_sweep": "sweep azijskog low-a (00-06 UTC) i zatvaranje natrag, 07-16 UTC",
    "bos": "BOS: zatvaranje iznad zadnjeg potvrđenog swing high-a (fraktal {n})",
    "killzone": "killzona {zname}",
    "qt_quarter": "QT dnevni kvartal Q{q}",
    "true_open": "zatvaranje ispod true opena (04:00 UTC)",
    "discount": "zatvaranje u donjih {p} % raspona prethodnog dana",
    "hour": "sat {h}:00 UTC",
    "weekday": "dan {dname}",
}
DAYS = ["ponedjeljak", "utorak", "srijeda", "četvrtak", "petak", "subota", "nedjelja"]


UA = {"User-Agent": "SmartTrade/1.0"}
START = pd.Timestamp("2021-01-01", tz="UTC")
INTERVAL = {"H1": ("1h", 3_600_000), "H4": ("4h", 4 * 3_600_000), "D": ("1d", 86_400_000)}


# ------------------------------------------------------------------ data (Binance public klines, no key)
def fetch(sym: str, tf: str, start: pd.Timestamp, end: pd.Timestamp | None = None) -> pd.DataFrame:
    iv, step = INTERVAL[tf]
    rows: list[list] = []
    t = int(start.timestamp() * 1000)
    stop = int((end or pd.Timestamp.now(tz="UTC")).timestamp() * 1000)
    while t < stop:
        url = f"https://data-api.binance.vision/api/v3/klines?symbol={sym}&interval={iv}&limit=1000&startTime={t}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            part = json.loads(r.read())
        if not part:
            break
        rows += part
        t = part[-1][0] + step
        time.sleep(0.1)
    now_ms = int(time.time() * 1000)
    rows = [k for k in rows if k[6] < now_ms]  # closed candles only
    idx = pd.to_datetime([k[0] for k in rows], unit="ms", utc=True)
    df = pd.DataFrame(
        {
            "open": [float(k[1]) for k in rows],
            "high": [float(k[2]) for k in rows],
            "low": [float(k[3]) for k in rows],
            "close": [float(k[4]) for k in rows],
            "volume": [float(k[5]) for k in rows],
            "taker_buy": [float(k[9]) for k in rows],
        },
        index=idx,
    )
    return df[~df.index.duplicated()].sort_index()


def load(sym: str, tf: str, cache: Path, refresh: bool = True) -> pd.DataFrame:
    """Cached klines from START; only the missing tail is downloaded."""
    f = cache / f"{sym}_{tf}.pkl"
    df = pd.read_pickle(f) if f.exists() else None
    if df is None or df.empty:
        df = fetch(sym, tf, START)
    elif refresh:
        new = fetch(sym, tf, df.index[-1])
        df = pd.concat([df, new])
        df = df[~df.index.duplicated(keep="last")].sort_index()
    cache.mkdir(parents=True, exist_ok=True)
    df.to_pickle(f)
    return df


# ------------------------------------------------------------------ grammar
def validate(idea: dict[str, Any]) -> dict[str, Any]:
    """Clamp and normalise an idea; raises ValueError if it is not in the grammar."""
    tf = idea.get("timeframe", "H4")
    if tf not in ("H1", "H4", "D"):
        raise ValueError(f"timeframe {tf!r}")
    side = idea.get("direction", "long")
    if side not in ("long", "short", "both"):
        raise ValueError(f"direction {side!r}")
    conds = idea.get("entry") or []
    if not 1 <= len(conds) <= 3:
        raise ValueError("entry needs 1-3 conditions")
    clean = []
    for c in conds:
        kind = c.get("kind")
        if kind not in CONDITIONS:
            raise ValueError(f"condition {kind!r}")
        cc: dict[str, Any] = {"kind": kind}
        for p, (lo, hi) in CONDITIONS[kind].items():
            v = float(c.get(p, (lo + hi) / 2))
            v = min(hi, max(lo, v))
            cc[p] = int(round(v)) if p in INT_PARAMS else round(v, 2)
        if kind == "ema_trend" and cc["fast"] >= cc["slow"]:
            cc["fast"], cc["slow"] = min(cc["fast"], cc["slow"] - 1), cc["slow"]
        clean.append(cc)
    stop = min(4.0, max(1.0, float(idea.get("stop_atr", 2.0))))
    target = float(idea.get("target_r", 0) or 0)
    target = 0.0 if target <= 0 else min(5.0, max(1.0, target))
    bars = int(min(60 if tf != "H1" else 48, max(3, int(idea.get("max_bars", 20)))))
    name = str(idea.get("name") or "")[:80] or describe({"entry": clean, "direction": side})
    return {
        "name": name,
        "timeframe": tf,
        "direction": side,
        "entry": clean,
        "stop_atr": round(stop, 2),
        "target_r": round(target, 2),
        "max_bars": bars,
    }


def describe(idea: dict[str, Any]) -> str:
    extra = {"zname": "London 07-10 UTC", "dname": ""}
    parts = []
    for c in idea["entry"]:
        extra["zname"] = "New York 13-16 UTC" if c.get("z") == 1 else "London 07-10 UTC"
        extra["dname"] = DAYS[int(c.get("d", 0))]
        parts.append(DESCR[c["kind"]].format(**c, **extra))
    sides = {"long": "LONG", "short": "SHORT (zrcalno od)", "both": "LONG i SHORT (zrcalno)"}
    side = sides[idea.get("direction", "long")]
    return f"{side}: " + " i ".join(parts)


def random_idea(rng: random.Random, family: str = "base") -> dict[str, Any]:
    fam = FAMILIES[family]
    kinds = rng.sample(fam["kinds"], rng.randint(1, 3))
    if family == "ict" and not set(kinds) & set(ICT_KINDS):
        kinds[0] = rng.choice(ICT_KINDS)
    entry = []
    for k in kinds:
        c: dict[str, Any] = {"kind": k}
        for p, (lo, hi) in CONDITIONS[k].items():
            c[p] = rng.uniform(lo, hi)
        entry.append(c)
    return validate(
        {
            "timeframe": rng.choice(["H4", "H4", "D"]) if family == "base" else "H1",
            "direction": rng.choice(["long", "short", "both"]),
            "entry": entry,
            "stop_atr": rng.uniform(1, 4),
            "target_r": rng.choice([0, 1.5, 2, 3]),
            "max_bars": rng.randint(5, fam["max_bars"]),
        }
    )


# ------------------------------------------------------------------ indicators (causal: bar t uses bars <= t)
def ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def atr(h: np.ndarray, lo: np.ndarray, c: np.ndarray, n: int = 14) -> np.ndarray:
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum.reduce([h - lo, np.abs(h - pc), np.abs(lo - pc)])
    return pd.Series(tr).ewm(alpha=1 / n, adjust=False).mean().to_numpy()


def rsi(c: np.ndarray, n: int) -> np.ndarray:
    d = np.diff(c, prepend=c[0])
    up = pd.Series(np.maximum(d, 0)).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    dn = pd.Series(np.maximum(-d, 0)).ewm(alpha=1 / n, adjust=False).mean().to_numpy()
    rs = np.divide(up, dn, out=np.full_like(up, np.inf), where=dn > 0)
    return 100 - 100 / (1 + rs)


def _day_ref(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """(asia high, asia low, true open, hour): Asia = 00-06 UTC of the same date, known from 06:00; true open = open of
    the 04:00 UTC bar, known from 04:00. NaN before they are known."""
    idx = pd.DatetimeIndex(df.index)
    hour = idx.hour.to_numpy()
    day = idx.normalize()
    asia = hour < 6
    ah = pd.Series(np.where(asia, df["high"], np.nan), index=idx).groupby(day).cummax()
    al = pd.Series(np.where(asia, df["low"], np.nan), index=idx).groupby(day).cummin()
    ah = ah.groupby(day).ffill().to_numpy().copy()
    al = al.groupby(day).ffill().to_numpy().copy()
    ah[hour < 6], al[hour < 6] = np.nan, np.nan
    to = pd.Series(np.where(hour == 4, df["open"], np.nan), index=idx).groupby(day).ffill().to_numpy().copy()
    to[hour < 4] = np.nan
    return ah, al, to, hour


def _prev_day(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    idx = pd.DatetimeIndex(df.index)
    day = idx.normalize()
    g = df.groupby(day).agg(hi=("high", "max"), lo=("low", "min")).shift(1)
    return g["hi"].reindex(day).to_numpy(), g["lo"].reindex(day).to_numpy()


def condition(df: pd.DataFrame, c: dict[str, Any], sign: int) -> np.ndarray:
    """Boolean array: condition true at bar t (long if sign = 1, mirrored if sign = -1)."""
    o = df
    cl, h, lo = o["close"].to_numpy(), o["high"].to_numpy(), o["low"].to_numpy()
    k = c["kind"]
    if k in ICT_CONDITIONS:
        return ict_condition(df, c, sign, cl, h, lo)
    if k == "breakout":
        if sign > 0:
            ref = pd.Series(h).shift(1).rolling(c["n"]).max().to_numpy()
            return cl > ref
        ref = pd.Series(lo).shift(1).rolling(c["n"]).min().to_numpy()
        return cl < ref
    if k == "ema_trend":
        f, s = ema(cl, c["fast"]), ema(cl, c["slow"])
        return f > s if sign > 0 else f < s
    if k in ("rsi_below", "rsi_above"):
        r = rsi(cl, c["n"])
        below = k == "rsi_below"
        if sign < 0:  # mirror: RSI < level <-> RSI > 100 - level
            below = not below
            lvl = 100 - c["level"]
        else:
            lvl = c["level"]
        return r < lvl if below else r > lvl
    if k == "momentum":
        m = cl / pd.Series(cl).shift(c["n"]).to_numpy() - 1
        return m * sign > c["pct"] / 100
    if k == "squeeze":
        a = atr(h, lo, cl) / cl
        p = pd.Series(a).rolling(c["n"]).quantile(c["pctile"] / 100).to_numpy()
        return a < p  # same for both sides
    if k == "pullback":
        e = ema(cl, c["n"])
        return cl < e if sign > 0 else cl > e
    if k == "taker_delta":
        if "taker_buy" not in o:
            return np.zeros(len(o), bool)
        d = 2 * o["taker_buy"].to_numpy() - o["volume"].to_numpy()
        s = pd.Series(d)
        z = ((s - s.shift(1).rolling(c["n"]).mean()) / s.shift(1).rolling(c["n"]).std()).to_numpy()
        return z * sign > c["z"]
    raise ValueError(k)


def ict_condition(
    df: pd.DataFrame, c: dict[str, Any], sign: int, cl: np.ndarray, h: np.ndarray, lo: np.ndarray
) -> np.ndarray:
    k = c["kind"]
    hs, ls = pd.Series(h), pd.Series(lo)
    if k == "fvg_retest":
        if sign > 0:  # bullish FVG at j: low[j] > high[j-2]; zone [high[j-2], low[j]], formed before t
            gap = ls > hs.shift(2)
            top = ls.where(gap).ffill(limit=c["k"]).shift(1)
            bot = hs.shift(2).where(gap).ffill(limit=c["k"]).shift(1)
            return ((ls <= top) & (pd.Series(cl) > bot)).to_numpy()
        gap = hs < ls.shift(2)
        bot = hs.where(gap).ffill(limit=c["k"]).shift(1)
        top = ls.shift(2).where(gap).ffill(limit=c["k"]).shift(1)
        return ((hs >= bot) & (pd.Series(cl) < top)).to_numpy()
    if k == "sweep":
        if sign > 0:
            ref = ls.shift(1).rolling(c["n"]).min().to_numpy()
            return (lo < ref) & (cl > ref)
        ref = hs.shift(1).rolling(c["n"]).max().to_numpy()
        return (h > ref) & (cl < ref)
    if k in ("asia_sweep", "true_open"):
        ah, al, to, hour = _day_ref(df)
        if k == "true_open":
            return cl < to if sign > 0 else cl > to
        win = (hour >= 7) & (hour <= 16)
        if sign > 0:
            return win & (lo < al) & (cl > al)
        return win & (h > ah) & (cl < ah)
    if k == "bos":
        n = c["n"]
        if sign > 0:
            piv = hs.rolling(2 * n + 1, center=True).max() == hs  # swing high at j, confirmed at j + n
            level = hs.where(piv).shift(n).ffill()
            return ((pd.Series(cl) > level) & (pd.Series(cl).shift(1) <= level)).to_numpy()
        piv = ls.rolling(2 * n + 1, center=True).min() == ls
        level = ls.where(piv).shift(n).ffill()
        return ((pd.Series(cl) < level) & (pd.Series(cl).shift(1) >= level)).to_numpy()
    hour = pd.DatetimeIndex(df.index).hour.to_numpy()
    if k == "killzone":
        return (hour >= 7) & (hour <= 10) if c["z"] == 0 else (hour >= 13) & (hour <= 16)
    if k == "qt_quarter":
        return ((hour - 22) % 24) // 6 + 1 == c["q"]
    if k == "hour":
        return hour == c["h"]
    if k == "weekday":
        return pd.DatetimeIndex(df.index).dayofweek.to_numpy() == c["d"]
    if k == "discount":
        ph, pl = _prev_day(df)
        rng = ph - pl
        pos = np.divide(cl - pl, rng, out=np.full_like(cl, np.nan), where=rng > 0)
        return pos < c["p"] / 100 if sign > 0 else pos > 1 - c["p"] / 100
    raise ValueError(k)


def signals(df: pd.DataFrame, idea: dict[str, Any]) -> np.ndarray:
    """+1 / -1 / 0 per bar (signal on that bar's close)."""
    out = np.zeros(len(df), int)
    sides = {"long": [1], "short": [-1], "both": [1, -1]}[idea["direction"]]
    for s in sides:
        ok = np.ones(len(df), bool)
        for c in idea["entry"]:
            ok &= np.nan_to_num(condition(df, c, s), nan=0).astype(bool)
        out[ok & (out == 0)] = s
    return out


# ------------------------------------------------------------------ backtest
def cost_frac(sym: str, price: float) -> float:
    if sym.endswith("USDT"):
        return COST
    from lab.spec5.common import cost_price

    return cost_price(sym, price) / price


def backtest(
    df: pd.DataFrame, idea: dict[str, Any], sym: str = "BTCUSDT", sig: np.ndarray | None = None
) -> list[dict[str, Any]]:
    """Trades (net R after cost). Entry at the next open; SL first when SL and TP share a bar; gaps fill at the open.
    `sig` overrides the idea's signals (round 43 luck test: shuffled signals, same exits)."""
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    cf = cost_frac(sym, float(np.nanmedian(c))) if len(c) else COST
    a = atr(h, lo, c)
    sig = signals(df, idea) if sig is None else sig
    idx = df.index
    trades, t = [], 0
    n = len(df)
    while t < n - 1:
        d = sig[t]
        if d == 0 or not np.isfinite(a[t]):
            t += 1
            continue
        e = t + 1
        entry = o[e]
        risk = idea["stop_atr"] * a[t]
        if risk <= 0:
            t += 1
            continue
        sl = entry - d * risk
        tp = entry + d * idea["target_r"] * risk if idea["target_r"] > 0 else None
        last = min(e + idea["max_bars"] - 1, n - 1)
        exit_px, exit_i, why = c[last], last, "vrijeme"
        for i in range(e, last + 1):
            if (lo[i] <= sl) if d > 0 else (h[i] >= sl):
                exit_px = min(sl, o[i]) if d > 0 else max(sl, o[i])
                exit_i, why = i, "SL"
                break
            if tp is not None and ((h[i] >= tp) if d > 0 else (lo[i] <= tp)):
                exit_px = max(tp, o[i]) if d > 0 else min(tp, o[i])
                exit_i, why = i, "TP"
                break
        net_r = ((exit_px - entry) * d - cf * entry) / risk
        trades.append(
            {
                "signal_time": int(idx[t].timestamp()),
                "entry_time": int(idx[e].timestamp()),
                "exit_time": int(idx[exit_i].timestamp()),
                "dir": int(d),
                "entry": float(entry),
                "exit": float(exit_px),
                "net_r": float(net_r),
                "why": why,
            }
        )
        t = exit_i + 1 if exit_i > t else t + 1
    return trades


def stats(r: list[float]) -> dict[str, Any]:
    x = np.array(r, float)
    n = len(x)
    if not n:
        return {"n": 0, "mean_r": None, "p": None, "win": None, "pf": None}
    gain, loss = x[x > 0].sum(), -x[x < 0].sum()
    return {
        "n": n,
        "mean_r": float(x.mean()),
        "p": p_value_positive_mean(x) if n >= 2 else None,
        "win": float((x > 0).mean()),
        "pf": float(gain / loss) if loss > 0 else None,
    }


def split_r(trades_by_sym: dict[str, list[dict[str, Any]]]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {"train": [], "valid": [], "test": []}
    for trades in trades_by_sym.values():
        for tr in trades:
            ts = pd.Timestamp(tr["signal_time"], unit="s", tz="UTC")
            part = "train" if ts < TRAIN_END else "valid" if ts < VALID_END else "test" if ts < TEST_END else None
            if part:
                out[part].append(tr["net_r"])
    return out


# ------------------------------------------------------------------ round 43 sieves
CATEGORICAL = {"h", "d", "q", "z"}  # hour, weekday, quarter, killzone (taker_delta z is a threshold, see below)
NEIGHBOUR_MIN = 2 / 3
LUCK_DRAWS, LUCK_SEED, LUCK_ALPHA = 200, 43, 0.05


def neighbours(idea: dict[str, Any]) -> list[dict[str, Any]]:
    """Each numeric parameter moved x0.8 and x1.2 on its own, clamped by the grammar (round 43)."""
    out: list[dict[str, Any]] = []
    for f in (0.8, 1.2):
        for i, c in enumerate(idea["entry"]):
            for p, v in c.items():
                if p == "kind" or (p in CATEGORICAL and not (p == "z" and c["kind"] == "taker_delta")):
                    continue
                nb = {**idea, "entry": [dict(x) for x in idea["entry"]]}
                nb["entry"][i][p] = v * f
                out.append(validate(nb))
        for p in ("stop_atr", "target_r", "max_bars"):
            if p == "target_r" and not idea["target_r"]:
                continue
            out.append(validate({**idea, p: idea[p] * f}))
    uniq, seen = [], {json.dumps(idea, sort_keys=True)}
    for nb in out:
        k = json.dumps(nb, sort_keys=True)
        if k not in seen:
            seen.add(k)
            uniq.append(nb)
    return uniq


def stability(idea: dict[str, Any], data: dict[str, pd.DataFrame]) -> dict[str, Any]:
    """Share of neighbours with mean net R > 0 on train + validation together."""
    nbs = neighbours(idea)
    good = 0
    for nb in nbs:
        parts = split_r({s: backtest(df, nb, s) for s, df in data.items()})
        r = parts["train"] + parts["valid"]
        good += bool(r) and float(np.mean(r)) > 0
    share = good / len(nbs) if nbs else 0.0
    return {"neighbours": len(nbs), "positive": good, "share": share, "passes": bool(nbs) and share >= NEIGHBOUR_MIN}


def luck(idea: dict[str, Any], data: dict[str, pd.DataFrame], valid_mean: float) -> dict[str, Any]:
    """Shuffle the idea's validation-period signals across that period's bars (same count and directions, same
    exits), LUCK_DRAWS times; p = share of shuffles whose mean net R is at least the idea's (round 43)."""
    rng = np.random.default_rng(LUCK_SEED)
    segs = []
    for s, df in data.items():
        lo = int(np.searchsorted(df.index, TRAIN_END)) - 30
        hi = int(np.searchsorted(df.index, VALID_END))
        lo = max(0, lo)
        seg = df.iloc[lo:hi]
        sig = signals(df, idea)[lo:hi].copy()
        sig[:30] = 0  # warm-up bars belong to training
        segs.append((s, seg, sig))
    worse = 0
    for _ in range(LUCK_DRAWS):
        r: list[float] = []
        for s, seg, sig in segs:
            body = sig[30:]
            shuffled = np.r_[sig[:30], rng.permutation(body)]
            r += [t["net_r"] for t in backtest(seg, idea, s, shuffled)]
        if r and float(np.mean(r)) >= valid_mean:
            worse += 1
    p = (worse + 1) / (LUCK_DRAWS + 1)
    return {"draws": LUCK_DRAWS, "p": p, "passes": p < LUCK_ALPHA}


def evaluate(
    idea: dict[str, Any],
    data: dict[str, pd.DataFrame],
    budget: int,
    mins: tuple[int, int, int] = (30, 15, 30),
    sieves43: bool = True,
) -> dict[str, Any]:
    """Pre-registered sieve. `budget` = number of ideas evaluated in this round so far, this one included.
    `mins` = minimum trades on train / validation / test (round 38: 30/15/30, round 41: 200/100/200)."""
    trades = {s: backtest(df, idea, s) for s, df in data.items()}
    parts = split_r(trades)
    tr, va = stats(parts["train"]), stats(parts["valid"])
    res: dict[str, Any] = {"train": tr, "stage": "trening"}
    if not (tr["n"] >= mins[0] and (tr["mean_r"] or 0) > 0):
        res["verdict"] = "pao na treningu"
        return res
    res["valid"], res["stage"] = va, "validacija"
    if not (va["n"] >= mins[1] and (va["mean_r"] or 0) > 0):
        res["verdict"] = "pao na validaciji"
        return res
    if sieves43:
        st = stability(idea, data)
        res["stability"] = st
        if not st["passes"]:
            res["verdict"] = "pao na stabilnosti"
            return res
        lk = luck(idea, data, float(va["mean_r"]))
        res["luck"] = lk
        if not lk["passes"]:
            res["verdict"] = "nije bolje od sreće"
            return res
    te = stats(parts["test"])
    res["test"], res["stage"] = te, "test"
    alpha = 0.05 / max(1, budget)
    res["alpha"] = alpha
    suspicious = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
    passed = te["n"] >= mins[2] and (te["mean_r"] or 0) > 0 and te["p"] is not None and te["p"] < alpha
    if passed and suspicious:
        res["verdict"] = "sumnja na grešku (PF > 2 ili win > 70 %)"
    elif passed:
        res["verdict"] = "prošao"
    else:
        res["verdict"] = "pao na testu"
    return res


def train_feedback(rows: list[dict[str, Any]], k: int = 30) -> list[dict[str, Any]]:
    """What an idea generator may see: the idea and its TRAINING result only (never validation or test)."""
    return [
        {"idea": r["idea"], "train_n": r["result"]["train"]["n"], "train_mean_r": r["result"]["train"]["mean_r"]}
        for r in rows[-k:]
    ]


# ------------------------------------------------------------------ freqtrade export (dry-run only)
def freqtrade_strategy(idea: dict[str, Any], class_name: str = "SmartTradeHunt") -> str:
    """A freqtrade IStrategy that implements the same grammar (long side; freqtrade spot cannot short).

    The stop is ATR-based and the time exit is max_bars candles, as in the backtest. Generated for dry-run only.
    """
    tf = {"H1": "1h", "H4": "4h", "D": "1d"}[idea["timeframe"]]
    hours = {"1h": 1, "4h": 4, "1d": 24}[tf]
    lines = []
    for i, c in enumerate(idea["entry"]):
        k = c["kind"]
        if k == "breakout":
            lines.append(f"df['c{i}'] = df['close'] > df['high'].shift(1).rolling({c['n']}).max()")
        elif k == "ema_trend":
            lines.append(
                f"df['c{i}'] = df['close'].ewm(span={c['fast']}, adjust=False).mean() > "
                f"df['close'].ewm(span={c['slow']}, adjust=False).mean()"
            )
        elif k in ("rsi_below", "rsi_above"):
            op = "<" if k == "rsi_below" else ">"
            lines.append(f"df['c{i}'] = _rsi(df['close'], {c['n']}) {op} {c['level']}")
        elif k == "momentum":
            lines.append(f"df['c{i}'] = df['close'] / df['close'].shift({c['n']}) - 1 > {c['pct'] / 100}")
        elif k == "squeeze":
            q = c["pctile"] / 100
            lines.append(f"_a = _atr(df) / df['close']\n        df['c{i}'] = _a < _a.rolling({c['n']}).quantile({q})")
        elif k == "pullback":
            lines.append(f"df['c{i}'] = df['close'] < df['close'].ewm(span={c['n']}, adjust=False).mean()")
        elif k == "taker_delta":
            lines.append(f"df['c{i}'] = False  # taker volume is not in freqtrade's OHLCV")
        else:
            lines.append(f"df['c{i}'] = False  # {k}: not exported yet, see SmartTrade for the exact rule")
    cond = " & ".join(f"df['c{i}']" for i in range(len(idea["entry"])))
    body = "\n        ".join(lines)
    roi = "{'0': 100}"
    note = "" if idea["direction"] != "short" else "\n# NOTE: the tested idea is SHORT; spot freqtrade cannot short."
    return f'''"""Generated by SmartTrade (round 38). {describe(idea)}
NEPOTVRĐENO. Dry-run only: config must keep "dry_run": true. Informativno, nije financijski savjet.{note}
"""
from datetime import timedelta

import numpy as np
from freqtrade.strategy import IStrategy


def _rsi(c, n):
    d = c.diff().fillna(0)
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _atr(df, n=14):
    pc = df["close"].shift(1).fillna(df["close"])
    tr = np.maximum.reduce([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()])
    return tr.ewm(alpha=1 / n, adjust=False).mean()


class {class_name}(IStrategy):
    timeframe = "{tf}"
    can_short = False
    minimal_roi = {roi}
    stoploss = -0.99  # real stop below (ATR based)
    use_custom_stoploss = True
    process_only_new_candles = True
    startup_candle_count = 220

    def populate_indicators(self, df, metadata):
        {body}
        df["atr"] = _atr(df)
        return df

    def populate_entry_trend(self, df, metadata):
        df.loc[{cond}, "enter_long"] = 1
        return df

    def populate_exit_trend(self, df, metadata):
        return df

    def custom_stoploss(self, pair, trade, current_time, current_rate, current_profit, after_fill, **kwargs):
        df, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        before = df[df["date"] <= trade.open_date_utc]
        if before.empty:
            return None
        stop = trade.open_rate - {idea["stop_atr"]} * float(before["atr"].iloc[-1])
        return stop / current_rate - 1

    def custom_exit(self, pair, trade, current_time, current_rate, current_profit, **kwargs):
        if current_time - trade.open_date_utc >= timedelta(hours={hours * idea["max_bars"]}):
            return "vrijeme"
        df, _ = self.dp.get_analyzed_dataframe(pair, self.timeframe)
        risk = {idea["stop_atr"]} * float(df["atr"].iloc[-1]) / trade.open_rate
        if {idea["target_r"]} > 0 and current_profit >= {idea["target_r"]} * risk:
            return "cilj"
        return None
'''
