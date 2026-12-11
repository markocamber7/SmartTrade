"""Round 116: trading bots proposed by Grok and Gemini, rules ported by hand (their code is not executed).

PYTHONPATH=. python -m lab.aibots116
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "aibots116"
COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
START = int(pd.Timestamp("2020-12-01", tz="UTC").timestamp() * 1000)  # warm-up month
T0, T1 = pd.Timestamp("2021-01-01"), pd.Timestamp("2026-12-01")
FEE, SLIP = 0.001, 0.0002
ALPHA = 0.05 / 4


def klines(sym: str, tf: str) -> pd.DataFrame:
    cache = OUT / f"{sym}_{tf}.pkl"
    if cache.exists():
        return pd.read_pickle(cache)
    rows, t, end = [], START, int(T1.tz_localize("UTC").timestamp() * 1000)
    while t < end:
        r = requests.get(
            "https://data-api.binance.vision/api/v3/klines",
            params={"symbol": sym, "interval": tf, "startTime": t, "limit": 1000},
            timeout=60,
        )
        r.raise_for_status()
        k = r.json()
        if not k:
            break
        rows += k
        t = k[-1][0] + 1
        time.sleep(0.25)
    df = pd.DataFrame(
        [[x[0], *map(float, x[1:6])] for x in rows], columns=["t", "open", "high", "low", "close", "volume"]
    )
    df.index = pd.to_datetime(df.pop("t"), unit="ms")
    df = df[~df.index.duplicated()].loc[: T1 - pd.Timedelta("1ms")]
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(cache)
    print(sym, tf, len(df), flush=True)
    return df


# ---------------- G1 Grok: Supertrend + EMA200, 1h ----------------
def supertrend(df: pd.DataFrame, period: int = 10, mult: float = 3.0) -> tuple[np.ndarray, np.ndarray]:
    h, lo, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - lo, (h - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.rolling(period).mean().to_numpy()
    hl2 = ((h + lo) / 2).to_numpy()
    up, dn = hl2 + mult * atr, hl2 - mult * atr
    cc = c.to_numpy()
    n = len(cc)
    st, d = np.full(n, np.nan), np.zeros(n, dtype=int)
    for i in range(period, n):
        if i == period:
            st[i], d[i] = up[i], 1
            continue
        if cc[i] > st[i - 1]:
            d[i] = 1
        elif cc[i] < st[i - 1]:
            d[i] = -1
        else:
            d[i] = d[i - 1]
        if d[i] == 1:
            st[i] = max(dn[i], st[i - 1]) if d[i - 1] == 1 else dn[i]
        else:
            st[i] = min(up[i], st[i - 1]) if d[i - 1] == -1 else up[i]
    return st, d


def grok(df: pd.DataFrame) -> pd.DataFrame:
    st, d = supertrend(df)
    ema = df["close"].ewm(span=200, adjust=False).mean().to_numpy()
    c, t = df["close"].to_numpy(), df.index
    pos, entry, et, out = 0, 0.0, None, []
    for i in range(211, len(c)):
        if pos == 1 and (d[i] == -1 or c[i] < st[i]):
            out.append({"t": et, "side": 1, "net": c[i] / entry - 1 - 2 * FEE})
            pos = 0
        elif pos == -1 and (d[i] == 1 or c[i] > st[i]):
            out.append({"t": et, "side": -1, "net": entry / c[i] - 1 - 2 * FEE})
            pos = 0
        if pos == 0:
            if d[i - 1] == -1 and d[i] == 1 and c[i] > ema[i]:
                pos, entry, et = 1, c[i], t[i]
            elif d[i - 1] == 1 and d[i] == -1 and c[i] < ema[i]:
                pos, entry, et = -1, c[i], t[i]
    return pd.DataFrame(out)


# ---------------- G2-G4 Gemini, 15m ----------------
def base(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    h, lo, c = df["high"], df["low"], df["close"]
    tr = pd.concat([h - lo, (h - c.shift()).abs(), (lo - c.shift()).abs()], axis=1).max(axis=1)
    w = {"alpha": 1 / 14, "min_periods": 14, "adjust": False}
    df["atr"] = tr.ewm(**w).mean()
    dl = c.diff()
    rs = dl.clip(lower=0).ewm(**w).mean() / (-dl.clip(upper=0)).ewm(**w).mean().replace(0, np.nan)
    df["rsi"] = 100 - 100 / (1 + rs)
    um, dm = h.diff(), -lo.diff()
    pdm = pd.Series(np.where((um > dm) & (um > 0), um, 0.0), index=df.index)
    mdm = pd.Series(np.where((dm > um) & (dm > 0), dm, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(**w).mean() / df["atr"]
    mdi = 100 * mdm.ewm(**w).mean() / df["atr"]
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    df["adx"] = dx.ewm(**w).mean()
    df["vol_sma"] = df["volume"].rolling(20).mean()
    return df


def sig_bb(df: pd.DataFrame) -> tuple[pd.Series, float, float]:
    mid = df["close"].rolling(20).mean()
    sd = df["close"].rolling(20).std(ddof=0)
    ub, lb = mid + 2 * sd, mid - 2 * sd
    rng = df["adx"] < 30
    c = df["close"]
    lg = (c.shift(1) < lb.shift(1)) & (c >= lb) & (df["rsi"] < 38) & rng
    sh = (c.shift(1) > ub.shift(1)) & (c <= ub) & (df["rsi"] > 62) & rng
    return lg.astype(int) - sh.astype(int), 1.5, 2.1


def sig_donchian(df: pd.DataFrame) -> tuple[pd.Series, float, float]:
    up = df["high"].rolling(20).max().shift(1)
    dn = df["low"].rolling(20).min().shift(1)
    ok = (df["adx"] > 22) & (df["volume"] > df["vol_sma"] * 1.1)
    c = df["close"]
    lg = (c > up) & (c.shift(1) <= up.shift(1)) & ok
    sh = (c < dn) & (c.shift(1) >= dn.shift(1)) & ok
    return lg.astype(int) - sh.astype(int), 2.0, 5.0


def sig_macd(df: pd.DataFrame) -> tuple[pd.Series, float, float]:
    c = df["close"]
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    sg = macd.ewm(span=9, adjust=False).mean()
    e200 = c.ewm(span=200, adjust=False).mean()
    act = df["volume"] > df["vol_sma"] * 0.8
    lg = (c > e200) & (macd.shift(1) <= sg.shift(1)) & (macd > sg) & (macd < 0) & act
    sh = (c < e200) & (macd.shift(1) >= sg.shift(1)) & (macd < sg) & (macd > 0) & act
    return lg.astype(int) - sh.astype(int), 1.5, 3.0


def gemini(df: pd.DataFrame, fn: Any) -> pd.DataFrame:
    b = base(df)
    s, slm, tpm = fn(b)
    ok = b[["atr", "rsi", "adx", "vol_sma"]].notna().all(axis=1) & (np.arange(len(b)) >= 200)
    sig = s.where(ok, 0).to_numpy()
    o, h, lo, atr, t = b["open"].to_numpy(), b["high"].to_numpy(), b["low"].to_numpy(), b["atr"].to_numpy(), b.index
    pos, out = None, []
    for i in range(1, len(b)):
        if pos is not None:
            ex = None
            if pos["side"] == 1:
                if lo[i] <= pos["sl"]:
                    ex = pos["sl"] * (1 - SLIP)
                elif h[i] >= pos["tp"]:
                    ex = pos["tp"] * (1 - SLIP)
            else:
                if h[i] >= pos["sl"]:
                    ex = pos["sl"] * (1 + SLIP)
                elif lo[i] <= pos["tp"]:
                    ex = pos["tp"] * (1 + SLIP)
            if ex is not None:
                gross = (ex - pos["entry"]) * pos["side"]
                fees = FEE * (pos["entry"] + ex)
                out.append(
                    {
                        "t": pos["t"],
                        "side": pos["side"],
                        "net": (gross - fees) / pos["risk"],
                        "pct": (gross - fees) / pos["entry"],
                    }
                )
                pos = None
        if pos is None and sig[i - 1] != 0:
            d = atr[i - 1] * slm
            if not d > 0:
                continue
            side = int(sig[i - 1])
            e = o[i] * (1 + SLIP * side)
            pos = {
                "side": side,
                "entry": e,
                "sl": e - side * d,
                "tp": e + side * atr[i - 1] * tpm,
                "risk": d,
                "t": t[i],
            }
    return pd.DataFrame(out)


def evaluate(tr: pd.DataFrame) -> dict[str, Any]:
    tr = tr[(tr.t >= T0) & (tr.t < T1)].sort_values("t").reset_index(drop=True)
    r = tr.net.to_numpy()
    st = stats(r)
    h = len(tr) // 2
    yrs = tr.groupby(tr.t.dt.year).net.mean()
    coins = tr.groupby("coin").net.mean()
    res = {
        **st,
        "halves": [float(tr.net.iloc[:h].mean()), float(tr.net.iloc[h:].mean())],
        "coins": {k: round(float(v), 4) for k, v in coins.items()},
        "years": {int(k): round(float(v), 4) for k, v in yrs.items()},
        "trades_per_year": round(len(tr) / 5.92, 0),
    }
    if "pct" in tr:
        res["mean_pct"] = float(tr.pct.mean() * 100)
    res["passed"] = bool(
        st["n"] >= 200
        and st["mean_r"] > 0
        and st["p"] < ALPHA
        and min(res["halves"]) > 0
        and (coins > 0).sum() >= 3
        and (yrs > 0).sum() >= 4
        and (st["without_top5"] or -1) > 0
    )
    return res


def run() -> dict[str, Any]:
    res: dict[str, Any] = {"round": 116}
    g1, g = [], {"G2_bb_reversion": [], "G3_donchian_adx": [], "G4_macd_zero": []}
    fns = {"G2_bb_reversion": sig_bb, "G3_donchian_adx": sig_donchian, "G4_macd_zero": sig_macd}
    for c in COINS:
        g1.append(grok(klines(c, "1h")).assign(coin=c))
        m15 = klines(c, "15m")
        for k, fn in fns.items():
            g[k].append(gemini(m15, fn).assign(coin=c))
    res["G1_grok_supertrend_ema_pct"] = evaluate(pd.concat(g1))
    for k, v in g.items():
        res[k] = evaluate(pd.concat(v))
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(), indent=1, default=str))
