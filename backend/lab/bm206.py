"""Krug 206: Bookmap / DeepChart proxies from trades (avg trade size = volume / count) on PAXG and EUR 1m.

PYTHONPATH=. python -m lab.bm206
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

D = Path(__file__).parent / "output" / "of206"
OUT = Path(__file__).parent / "output" / "bm206.json"
COST = {"PAXGUSDT": 0.00025, "EURUSDT": 0.00016}
TRAIN_END, TEST_MID = pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2025-06-01", tz="UTC")
HOLD = 240


def load(sym: str) -> pd.DataFrame:
    d = pd.concat([pd.read_pickle(f) for f in sorted(D.glob(f"{sym}_*.pkl"))]).sort_index()
    d = d[~d.index.duplicated()]
    return d[d.index.weekday < 5]


def features(d: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=d.index)
    size = (d["volume"] / d["count"].where(d["count"] > 0)).to_numpy()
    vol = d["volume"].to_numpy()
    day = d.index.floor("D")
    days = day.unique()
    pos = np.searchsorted(day.values, days.values)
    pos = np.r_[pos, len(d)]
    s_thr = np.full(len(d), np.nan)
    v_thr = np.full(len(d), np.nan)
    for k in range(30, len(days)):
        a, b = pos[k - 30], pos[k]
        s = size[a:b]
        s = s[np.isfinite(s)]
        if len(s) < 1000:
            continue
        s_thr[pos[k] : pos[k + 1]] = np.quantile(s, 0.995)
        v_thr[pos[k] : pos[k + 1]] = np.quantile(vol[a:b], 0.95)
    f["big"] = (size >= s_thr) & (vol >= v_thr)
    delta = 2 * d["taker_buy"] - d["volume"]
    f["imb"] = (delta / d["volume"].where(d["volume"] > 0)).fillna(0.0)
    f["d"] = np.sign(delta)
    m15 = d.resample("15min").agg({"high": "max", "low": "min", "close": "last"}).dropna()
    pc = m15["close"].shift(1)
    tr = pd.concat([m15["high"] - m15["low"], (m15["high"] - pc).abs(), (m15["low"] - pc).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, adjust=False).mean()
    atr.index = atr.index + pd.Timedelta(minutes=15)
    f["atr"] = atr.reindex(d.index, method="ffill")
    f["move"] = d["close"] - d["open"]
    f["hi4"] = d["high"].rolling(240).max().shift(1)
    f["lo4"] = d["low"].rolling(240).min().shift(1)
    return f


def signals(d: pd.DataFrame, f: pd.DataFrame, model: str) -> np.ndarray:
    big, imb, dd, atr, mv = (f[k].to_numpy() for k in ("big", "imb", "d", "atr", "move"))
    s = np.zeros(len(d), dtype=int)
    ok = big & np.isfinite(atr) & (atr > 0)
    if model == "BM1":
        m = ok & (np.abs(imb) >= 0.3) & (np.sign(mv) == dd) & (dd != 0)
        s[m] = dd[m]
    elif model == "BM2":
        m = ok & (np.abs(imb) >= 0.5) & (dd != 0) & (mv * dd <= 0.1 * atr)
        s[m] = -dd[m]
    else:
        h, lo, c = (d[k].to_numpy() for k in ("high", "low", "close"))
        hi4, lo4 = f["hi4"].to_numpy(), f["lo4"].to_numpy()
        up = ok & (dd > 0) & (h > hi4) & (c < hi4)
        dn = ok & (dd < 0) & (lo < lo4) & (c > lo4)
        s[up], s[dn] = -1, 1
    return s


def outcome(o, h, lo, c, i, d, risk, cost) -> tuple[float, int]:
    e = i + 1
    entry = o[e]
    sl, tp = entry - d * risk, entry + 2 * d * risk
    last = min(e + HOLD - 1, len(o) - 1)
    for k in range(e, last + 1):
        if (lo[k] <= sl) if d > 0 else (h[k] >= sl):
            px = min(sl, o[k]) if d > 0 else max(sl, o[k])
            return ((px - entry) * d - cost * entry) / risk, k
        if (h[k] >= tp) if d > 0 else (lo[k] <= tp):
            px = max(tp, o[k]) if d > 0 else min(tp, o[k])
            return ((px - entry) * d - cost * entry) / risk, k
    return ((c[last] - entry) * d - cost * entry) / risk, last


def trades(d: pd.DataFrame, f: pd.DataFrame, sig: np.ndarray, cost: float) -> list[dict]:
    o, h, lo, c = (d[k].to_numpy() for k in ("open", "high", "low", "close"))
    atr = f["atr"].to_numpy()
    out, i, n = [], 0, len(d) - 2
    idx = np.flatnonzero(sig)
    j = 0
    while j < len(idx):
        i = idx[j]
        if i >= n:
            break
        dd = int(sig[i])
        r, x = outcome(o, h, lo, c, i, dd, atr[i], cost)
        r_opp, _ = outcome(o, h, lo, c, i, -dd, atr[i], cost)
        out.append({"ts": d.index[i], "r": r, "r_opp": r_opp})
        j = int(np.searchsorted(idx, x + 1))
    return out


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def main() -> None:
    data = {}
    for s in COST:
        d = load(s)
        data[s] = (d, features(d))
        print(s, len(d), int(data[s][1]["big"].sum()), flush=True)
    rng = np.random.default_rng(206)
    res = {}
    for model in ("BM1", "BM2", "BM3"):
        tr = []
        per = {}
        for s, (d, f) in data.items():
            t = trades(d, f, signals(d, f, model), COST[s])
            per[s] = len(t)
            tr += t
        tr.sort(key=lambda x: x["ts"])
        train = np.array([t["r"] for t in tr if t["ts"] < TRAIN_END])
        test = [t for t in tr if t["ts"] >= TRAIN_END]
        te = np.array([t["r"] for t in test])
        opp = np.array([t["r_opp"] for t in test])
        ctrl = [float(np.where(rng.random(len(te)) < 0.5, te, opp).mean()) for _ in range(500)]
        h1 = te[[t["ts"] < TEST_MID for t in test]]
        h2 = te[[t["ts"] >= TEST_MID for t in test]]
        row = {
            "n_po_instrumentu": per,
            "train_n": len(train), "train_r": round(float(train.mean()), 4) if len(train) else None,
            "test_n": len(te), "test_r": round(float(te.mean()), 4) if len(te) else None,
            "p": round(p1(te), 5) if len(te) > 2 else None,
            "win": round(float((te > 0).mean()), 3) if len(te) else None,
            "h1": round(float(h1.mean()), 4) if len(h1) else None,
            "h2": round(float(h2.mean()), 4) if len(h2) else None,
            "ctrl_p95": round(float(np.percentile(ctrl, 95)), 4),
        }
        row["prolaz"] = bool(
            len(train) and row["train_r"] > 0 and row["test_n"] >= 50 and row["test_r"] > 0
            and row["p"] < 0.05 / 3 and (row["h1"] or 0) > 0 and (row["h2"] or 0) > 0
            and row["test_r"] > row["ctrl_p95"]
        )
        res[model] = row
        print(model, json.dumps(row), flush=True)
    OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
