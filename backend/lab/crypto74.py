"""Round 74: 12 untested crypto anomalies on the survivorship-free top-50 universe of round 51.

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.crypto74
"""

from __future__ import annotations

import glob
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab import survivor51 as S
from lab.ict66 import bh

OUT = Path(__file__).resolve().parent / "output" / "crypto74"
SIDE = 0.0009
K = 10
TRAIN = ("2018-01-01", "2022-12-31")
VAL = ("2023-01-01", "2023-12-31")
TEST = ("2024-01-01", "2026-11-30")


def load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    data = {Path(f).stem: pd.read_pickle(f) for f in sorted(glob.glob(str(S.OUT / "d" / "*.pkl")))}
    data = {k: v for k, v in data.items() if len(v)}
    uni = S.universe(data)
    c = pd.DataFrame({s: d["close"] for s, d in data.items()}).sort_index()
    q = pd.DataFrame({s: d["qvol"] for s, d in data.items()}).sort_index()
    uni = uni.reindex(c.index).fillna(False).astype(bool)
    return c, q, uni


def _cost(w_new: pd.Series, w_old: pd.Series) -> float:
    a = w_new.reindex(w_new.index.union(w_old.index)).fillna(0)
    b = w_old.reindex(a.index).fillna(0)
    return float((a - b).abs().sum() * SIDE)


def run() -> dict[str, Any]:
    c, q, uni = load()
    cf = c.ffill(limit=10)
    lr = np.log(c).diff()
    vol30 = lr.rolling(30, min_periods=25).std()
    max30 = c.pct_change().rolling(30, min_periods=25).max()
    wret1 = c / c.shift(7) - 1
    hi52 = c / c.rolling(365, min_periods=200).max()
    vshock = q.rolling(7).mean() / q.rolling(90, min_periods=60).mean()
    qrank = q.rolling(30, min_periods=30).mean().where(uni).rank(axis=1, ascending=False)
    newin = uni & ~uni.shift(30).fillna(False).astype(bool)
    sundays = [d for d in c.index if d.dayofweek == 6 and d >= pd.Timestamp("2018-01-01", tz="UTC")]
    btc = c["BTCUSDT"]
    btc_ok = btc > btc.rolling(200).mean()

    def pick(score: pd.DataFrame, t: pd.Timestamp, low: bool, mask: pd.DataFrame | None = None) -> list[str]:
        m = uni.loc[t] if mask is None else mask.loc[t]
        s = score.loc[t][m & score.loc[t].notna()]
        s = s.sort_values(ascending=low)
        return list(s.index[:K])

    def leg_series(sel: dict[pd.Timestamp, list[str]]) -> pd.Series:
        out = {}
        prev = pd.Series(dtype=float)
        for i, t in enumerate(sundays[:-1]):
            names = sel.get(t, [])
            t2 = sundays[i + 1]
            if not names:
                w = pd.Series(dtype=float)
                r = 0.0
            else:
                rr = (cf.loc[t2, names] / cf.loc[t, names] - 1).dropna()
                w = pd.Series(1 / len(rr), index=rr.index) if len(rr) else pd.Series(dtype=float)
                r = float(rr.mean()) if len(rr) else 0.0
            out[t2] = r - _cost(w, prev)
            prev = w
        return pd.Series(out)

    def members(t: pd.Timestamp) -> list[str]:
        return list(uni.columns[uni.loc[t].to_numpy()])

    U = leg_series({t: members(t) for t in sundays})
    legs = {
        "lowvol": leg_series({t: pick(vol30, t, True) for t in sundays}),
        "highvol": leg_series({t: pick(vol30, t, False) for t in sundays}),
        "losers": leg_series({t: pick(wret1, t, True) for t in sundays}),
        "vshock": leg_series({t: pick(vshock, t, False) for t in sundays}),
        "near_hi": leg_series({t: pick(hi52, t, False) for t in sundays}),
        "small": leg_series({t: pick(-qrank, t, True) for t in sundays}),  # ranks 41-50
        "big": leg_series({t: pick(qrank, t, True) for t in sundays}),  # ranks 1-10
        "newin": leg_series({t: list(uni.columns[newin.loc[t].to_numpy()]) for t in sundays}),
        "lowmax": leg_series({t: pick(max30, t, True) for t in sundays}),
    }
    # regime strategies (weekly, absolute)
    regime_basket = leg_series({t: members(t) if bool(btc_ok.loc[t]) else [] for t in sundays})
    regime_btc = leg_series({t: ["BTCUSDT"] if bool(btc_ok.loc[t]) else [] for t in sundays})
    # daily BTC calendar strategies (absolute)
    br = btc.pct_change()
    days = br.index
    wknd = pd.Series(days.dayofweek >= 5, index=days)
    dom = days.day
    dim = days.days_in_month
    tom = pd.Series((dom == dim) | (dom <= 3), index=days)

    def daily(pos: pd.Series) -> pd.Series:
        p = pos.astype(float)
        sw = (p - p.shift(1).fillna(0)).abs()
        return (p * br - sw * SIDE).dropna()

    series = {
        "H1_lowvol_minus_uni": legs["lowvol"] - U,
        "H2_lowvol_minus_highvol": legs["lowvol"] - legs["highvol"],
        "H3_losers_minus_uni": legs["losers"] - U,
        "H4_regime_basket": regime_basket,
        "H5_regime_btc": regime_btc,
        "H6_vshock_minus_uni": legs["vshock"] - U,
        "H7_near52wh_minus_uni": legs["near_hi"] - U,
        "H8_small_minus_big": legs["small"] - legs["big"],
        "H9_uni_minus_newin": U - legs["newin"],
        "H10_btc_weekend": daily(wknd),
        "H11_btc_turn_of_month": daily(tom),
        "H12_lowmax_minus_uni": legs["lowmax"] - U,
    }

    def st(x: pd.Series, lo: str, hi: str) -> dict[str, Any]:
        x = x[(x.index >= pd.Timestamp(lo, tz="UTC")) & (x.index <= pd.Timestamp(hi, tz="UTC"))].dropna()
        n = len(x)
        if n < 20:
            return {"n": n}
        m, sd = float(x.mean()), float(x.std(ddof=1))
        t = m / (sd / math.sqrt(n)) if sd > 0 else 0.0
        half = n // 2
        srt = np.sort(x.to_numpy())
        return {
            "n": n,
            "mean": m,
            "p": float(0.5 * math.erfc(t / math.sqrt(2))),
            "cum": float((1 + x).prod() - 1),
            "h1": float(x.iloc[:half].mean()),
            "h2": float(x.iloc[half:].mean()),
            "without_top5": float(srt[:-5].mean()),
            "by_year": {int(y): round(float((1 + g).prod() - 1), 4) for y, g in x.groupby(x.index.year)},
        }

    rows = []
    for name, x in series.items():
        rows.append({"h": name, "train": st(x, *TRAIN), "val": st(x, *VAL), "test": st(x, *TEST)})
    p = np.array([r["train"].get("p", 1.0) if r["train"].get("mean", -1) > 0 else 1.0 for r in rows])
    ok = bh(p, 0.10)
    surv = []
    for r, f in zip(rows, ok, strict=True):
        r["train_bh"] = bool(f and r["train"].get("mean", -1) > 0)
        if r["train_bh"] and r["val"].get("mean", -1) > 0:
            surv.append(r)
    k = max(len(surv), 1)
    for r in surv:
        te = r["test"]
        r["passes"] = bool(
            te.get("mean", -1) > 0 and te["p"] < 0.05 / k and te["h1"] > 0 and te["h2"] > 0 and te["without_top5"] > 0
        )
    res = {
        "round": 74,
        "n_train_bh": int(sum(r["train_bh"] for r in rows)),
        "n_val_survivors": len(surv),
        "passes": [r["h"] for r in surv if r.get("passes")],
        "rows": rows,
        "universe_ew": {"train": st(U, *TRAIN), "val": st(U, *VAL), "test": st(U, *TEST)},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    r = run()
    print("BH", r["n_train_bh"], "val", r["n_val_survivors"], "PASS", r["passes"])
    for row in r["rows"]:
        f = row
        print(
            f["h"],
            *[
                (part, f[part].get("n"), round(f[part].get("mean", 0), 4), round(f[part].get("p", 1), 4))
                for part in ("train", "val", "test")
            ],
            f.get("train_bh"),
            f.get("passes"),
        )
    print("universe", {k: (v.get("mean"), v.get("cum")) for k, v in r["universe_ew"].items()})
