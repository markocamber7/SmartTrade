"""Krug 216: weekend gap fill at the week open (OANDA H1 2005-2026), FX / gold / indices.

PYTHONPATH=. python -m lab.gap216
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.data import resample
from lab.fxtod209 import p1

O = Path(__file__).parent / "output"
CLS = {
    "forex": (["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"], 0.00032),
    "zlato": (["XAUUSD"], 0.0005),
    "indeksi": (["SPX500USD", "NAS100USD", "US30USD", "DE30EUR", "UK100GBP", "JP225USD"], 0.0006),
}
A, MID, B = (pd.Timestamp(x, tz="UTC") for x in ("2005-01-01", "2016-01-01", "2026-12-01"))
HOLD = 24


def sim(o, h, lo, c, i, d, risk, entry):
    sl, tp = entry - d * risk, entry + d * risk
    last = min(i + HOLD - 1, len(c) - 1)
    for k in range(i, last + 1):
        if (lo[k] <= sl) if d > 0 else (h[k] >= sl):
            return -1.0
        if (h[k] >= tp) if d > 0 else (lo[k] <= tp):
            return 1.0
    return d * (c[last] - entry) / risk


def trades(sym: str, cost: float) -> list[dict]:
    h1 = pd.read_pickle(O / "hunt205" / f"{sym}_H1.pkl")
    o, h, lo, c = (h1[k].to_numpy() for k in ("open", "high", "low", "close"))
    d1 = resample(h1, "D").dropna(subset=["open", "close"])
    pc = d1["close"].shift(1)
    tr = pd.concat([d1["high"] - d1["low"], (d1["high"] - pc).abs(), (d1["low"] - pc).abs()], axis=1).max(axis=1)
    atr = pd.Series(tr.ewm(alpha=1 / 14, adjust=False).mean().to_numpy(), index=d1["close_time"])
    gaps = np.flatnonzero(h1.index[1:] - h1.index[:-1] >= pd.Timedelta(hours=40)) + 1
    out = []
    for i in gaps:
        ts = h1.index[i]
        if not (A <= ts < B):
            continue
        a = atr[atr.index <= h1.index[i - 1] + pd.Timedelta(hours=1)]
        if a.empty:
            continue
        fri, entry = c[i - 1], o[i]
        gap = entry - fri
        if abs(gap) < 0.25 * a.iloc[-1] or gap == 0:
            continue
        d = -int(np.sign(gap))
        risk = abs(gap)
        cr = cost * entry / risk
        r = sim(o, h, lo, c, i, d, risk, entry) - cr
        r_opp = sim(o, h, lo, c, i, -d, risk, entry) - cr
        out.append({"ts": ts, "sym": sym, "r": r, "r_opp": r_opp})
    return out


def main() -> None:
    rng = np.random.default_rng(216)
    res = {}
    for k, (syms, cost) in CLS.items():
        tr = [t for s in syms for t in trades(s, cost)]
        df = pd.DataFrame(tr).set_index("ts").sort_index()
        r = df["r"].to_numpy()
        ctrl = [float(np.where(rng.random(len(r)) < 0.5, r, df["r_opp"].to_numpy()).mean()) for _ in range(1000)]
        per = {s: round(float(v), 4) for s, v in df.groupby("sym")["r"].mean().items()}
        pos, neg = r[r > 0].sum(), -r[r < 0].sum()
        row = {
            "n": len(r), "mean_r": round(float(r.mean()), 4), "p": round(p1(r), 6),
            "win": round(float((r > 0).mean()), 3), "pf": round(float(pos / neg), 2),
            "h1": round(float(df[df.index < MID]["r"].mean()), 4),
            "h2": round(float(df[df.index >= MID]["r"].mean()), 4),
            "po_instrumentu": per, "ctrl_p95": round(float(np.percentile(ctrl, 95)), 4),
        }
        need = 1 if len(syms) == 1 else int(np.ceil(2 * len(syms) / 3))
        row["prolaz"] = bool(
            row["n"] >= 100 and row["mean_r"] > 0 and row["p"] < 0.05 / 3 and row["h1"] > 0 and row["h2"] > 0
            and sum(v > 0 for v in per.values()) >= need and row["mean_r"] > row["ctrl_p95"]
        )
        row["sumnja"] = bool(row["win"] > 0.7 or row["pf"] > 2)
        res[k] = row
        print(k, json.dumps(row), flush=True)
    (O / "gap216.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
