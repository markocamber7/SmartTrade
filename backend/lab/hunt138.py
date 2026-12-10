"""Krug 138: noćni lov — nasumična dnevna pravila (gramatika kruga 38) na indeksima, forexu i kriptu.

PYTHONPATH=. python -m lab.hunt138 <scratchpad> <klasa> [n_ideja]
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab import hunt as H
from lab import tsmom73 as T
from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "hunt138"
KINDS = ["breakout", "ema_trend", "rsi_below", "rsi_above", "momentum", "squeeze", "pullback"]
MINS = (100, 50, 50)
CLASSES: dict[str, dict[str, Any]] = {
    "indeksi": {"cost": 0.0003, "swap": 0.0002, "split": ("2010-01-01", "2018-01-01", "2026-12-01")},
    "forex": {"cost": 0.0002, "swap": 0.0001, "split": ("2010-01-01", "2018-01-01", "2026-12-01")},
    "kripto": {"cost": 0.0018, "swap": 0.0, "split": ("2021-01-01", "2023-01-01", "2026-12-01")},
}
COINS = ["BTC", "ETH", "BNB", "XRP", "LTC", "ADA", "TRX", "ETC", "XLM", "NEO", "EOS", "QTUM", "IOTA", "ONT", "VET"]


def _close_only(s: pd.Series) -> pd.DataFrame:
    s = s.dropna()
    s = s[s > 0]
    s.index = pd.DatetimeIndex(s.index).tz_localize("UTC")
    return pd.DataFrame({"open": s, "high": s, "low": s, "close": s})


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if cls == "indeksi":
        src = {
            "NDX": ("fred81", "NASDAQ100"),
            "SPX": ("fred81", "SP500"),
            "DJIA": ("fred102", "DJIA"),
            "NIKKEI": ("fred92", "NIKKEI225"),
        }
        src |= {c: ("fred100", f"NASDAQNQ{c}LC") for c in ("AU", "CA", "CH", "DE", "FR", "GB", "HK", "KR")}
        return {k: _close_only(read(sp / d, sid)) for k, (d, sid) in src.items()}
    if cls == "forex":
        px, _ = T.load(sp / "fred73")
        return {a: _close_only(px[a].loc["1990-01-01":]) for a in T.FX}
    out = {}
    for c in COINS:
        d = pd.read_pickle(Path(__file__).parent / "output" / "survivor51" / "d" / f"{c}USDT.pkl")
        out[c] = d[["open", "high", "low", "close"]].astype(float)
    return out


def trade_list(df: pd.DataFrame, idea: dict[str, Any], cost: float, swap: float, sig: np.ndarray) -> list[dict]:
    """Trades: signal on close t, entry on open t+1, ATR stop, optional R target, time exit; SL before TP in one bar;
    gaps fill at the open. Net R after cost (fraction of entry per round trip) and swap per calendar night."""
    o, h, lo, c = (df[k].to_numpy() for k in ("open", "high", "low", "close"))
    a = H.atr(h, lo, c)
    idx = df.index
    out, t, n = [], 0, len(df)
    while t < n - 1:
        d = sig[t]
        if d == 0 or not np.isfinite(a[t]) or a[t] <= 0:
            t += 1
            continue
        e = t + 1
        entry, risk = o[e], idea["stop_atr"] * a[t]
        sl = entry - d * risk
        tp = entry + d * idea["target_r"] * risk if idea["target_r"] > 0 else None
        last = min(e + idea["max_bars"] - 1, n - 1)
        px, xi, why = c[last], last, "vrijeme"
        for i in range(e, last + 1):
            if (lo[i] <= sl) if d > 0 else (h[i] >= sl):
                px, xi, why = (min(sl, o[i]) if d > 0 else max(sl, o[i])), i, "SL"
                break
            if tp is not None and ((h[i] >= tp) if d > 0 else (lo[i] <= tp)):
                px, xi, why = (max(tp, o[i]) if d > 0 else min(tp, o[i])), i, "TP"
                break
        nights = (idx[xi] - idx[e]).days
        net = ((px - entry) * d - (cost + swap * nights) * entry) / risk
        out.append(
            {
                "signal_ts": idx[t],
                "entry_ts": idx[e],
                "exit_ts": idx[xi],
                "dir": int(d),
                "entry": float(entry),
                "exit": float(px),
                "net_r": float(net),
                "why": why,
                "open": xi == n - 1 and why == "vrijeme" and xi < e + idea["max_bars"] - 1,
            }
        )
        t = xi + 1 if xi > t else t + 1
    return out


class Hunt:
    def __init__(self, cls: str, sets: dict[str, pd.DataFrame]):
        self.cls, self.sets = cls, sets
        c = CLASSES[cls]
        self.cost, self.swap = c["cost"], c["swap"]
        self.split = [pd.Timestamp(x, tz="UTC") for x in c["split"]]
        self.sigfn, self.nbfn = H.signals, H.neighbours

    def backtest(self, df: pd.DataFrame, idea: dict[str, Any], sig: np.ndarray | None = None) -> list[tuple]:
        sig = self.sigfn(df, idea) if sig is None else sig
        return [(t["signal_ts"], t["net_r"]) for t in trade_list(df, idea, self.cost, self.swap, sig)]

    def parts(self, idea: dict[str, Any]) -> dict[str, list[float]]:
        p: dict[str, list[float]] = {"train": [], "valid": [], "test": []}
        for df in self.sets.values():
            for ts, r in self.backtest(df, idea):
                k = (
                    "train"
                    if ts < self.split[0]
                    else "valid"
                    if ts < self.split[1]
                    else "test"
                    if ts < self.split[2]
                    else None
                )
                if k:
                    p[k].append(r)
        return p

    def stability(self, idea: dict[str, Any]) -> dict[str, Any]:
        nbs = self.nbfn(idea)
        good = 0
        for nb in nbs:
            p = self.parts(nb)
            r = p["train"] + p["valid"]
            good += bool(r) and float(np.mean(r)) > 0
        share = good / len(nbs) if nbs else 0.0
        return {"neighbours": len(nbs), "share": share, "passes": bool(nbs) and share >= 2 / 3}

    def luck(self, idea: dict[str, Any], valid_mean: float) -> dict[str, Any]:
        rng = np.random.default_rng(43)
        segs = []
        for df in self.sets.values():
            lo = max(0, int(np.searchsorted(df.index, self.split[0])) - 30)
            hi = int(np.searchsorted(df.index, self.split[1]))
            if hi - lo <= 31:
                continue
            seg = df.iloc[lo:hi]
            sig = self.sigfn(df, idea)[lo:hi].copy()
            sig[:30] = 0
            segs.append((seg, sig))
        worse = 0
        for _ in range(200):
            r = []
            for seg, sig in segs:
                sh = np.r_[sig[:30], rng.permutation(sig[30:])]
                r += [x for _, x in self.backtest(seg, idea, sh)]
            if r and float(np.mean(r)) >= valid_mean:
                worse += 1
        p = (worse + 1) / 201
        return {"p": p, "passes": p < 0.05}

    def evaluate(self, idea: dict[str, Any]) -> dict[str, Any]:
        p = self.parts(idea)
        tr, va = H.stats(p["train"]), H.stats(p["valid"])
        res: dict[str, Any] = {"train": tr}
        if not (tr["n"] >= MINS[0] and (tr["mean_r"] or 0) > 0):
            return res | {"verdict": "pao na treningu"}
        res["valid"] = va
        if not (va["n"] >= MINS[1] and (va["mean_r"] or 0) > 0):
            return res | {"verdict": "pao na validaciji"}
        res["stability"] = st = self.stability(idea)
        if not st["passes"]:
            return res | {"verdict": "pao na stabilnosti"}
        res["luck"] = lk = self.luck(idea, float(va["mean_r"]))
        if not lk["passes"]:
            return res | {"verdict": "nije bolje od sreće"}
        res["test"] = H.stats(p["test"])
        return res | {"verdict": "do testa"}


def random_idea(rng: random.Random) -> dict[str, Any]:
    kinds = rng.sample(KINDS, rng.randint(1, 3))
    entry = [{"kind": k, **{p: rng.uniform(lo, hi) for p, (lo, hi) in H.CONDITIONS[k].items()}} for k in kinds]
    return H.validate(
        {
            "timeframe": "D",
            "direction": rng.choice(["long", "short", "both"]),
            "entry": entry,
            "stop_atr": rng.uniform(1, 4),
            "target_r": rng.choice([0, 1.5, 2, 3]),
            "max_bars": rng.randint(3, 60),
        }
    )


def main(scratch: str, cls: str, n: int = 600) -> None:
    hunt = Hunt(cls, data(Path(scratch), cls))
    rng = random.Random(f"138-{cls}")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [random_idea(rng) for _ in range(n)]
    for i in range(len(rows), n):
        rows.append({"id": i + 1, "idea": ideas[i], "text": H.describe(ideas[i]), "result": hunt.evaluate(ideas[i])})
        if (i + 1) % 10 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print(cls, i + 1, sum(r["result"]["verdict"] == "do testa" for r in rows), flush=True)
    tested = [r for r in rows if r["result"]["verdict"] == "do testa"]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["n"] >= 2 else 1.0 for r in tested])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    for r, m in zip(tested, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    from collections import Counter

    print(cls, Counter(r["result"]["verdict"] for r in rows))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 600)
