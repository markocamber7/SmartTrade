"""Krug 204: independent check of the 4 gold H4 passes on OANDA XAUUSD 2007-01 -> 2020-08 (HF bunqi, research only).

PYTHONPATH=. python -m lab.oanda204 <xau_h1.csv>
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab import hunt139 as L
from lab.hunt138 import trade_list
from lab.hunt140 import CLASSES

O = Path(__file__).parent / "output"
RULES = [("hunt140", 186), ("hunt140", 993), ("hunt150", 801), ("hunt175", 1963)]
A, MID, B = (pd.Timestamp(x, tz="UTC") for x in ("2007-01-01", "2014-01-01", "2020-09-01"))
P0, P1 = pd.Timestamp("2020-09-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")


def h4(raw: pd.DataFrame) -> pd.DataFrame:
    h = raw.copy()
    h.index = pd.to_datetime(h.pop("time"), unit="s", utc=True)
    h = h[~h.index.duplicated()].sort_index()[["open", "high", "low", "close"]].astype(float)
    h = h[h.index.weekday < 5]
    g = h.resample("4h", label="left", closed="left")
    d = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    return d.dropna()


def p1(x: list[float]) -> float:
    a = np.array(x)
    z = a.mean() / (a.std(ddof=1) / math.sqrt(len(a)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def main() -> None:
    df = h4(pd.read_csv(sys.argv[1]))
    paxg = pd.read_pickle(O / "hunt140" / "PAXGUSDT_H4.pkl")[["open", "high", "low", "close"]].astype(float)
    paxg = paxg[(paxg.index.weekday < 5) & (paxg.index < P1)]
    c = CLASSES["zlato"]
    res = {}
    for f, rid in RULES:
        idea = next(x for x in json.loads((O / f / "zlato.json").read_text()) if x["id"] == rid)["idea"]
        sig = L.signals(df, idea)
        tr = [t for t in trade_list(df, idea, c["cost"], c["swap"], sig) if A <= t["signal_ts"] < B]
        r = [t["net_r"] for t in tr]
        m = float(np.mean(r))
        h1 = [t["net_r"] for t in tr if t["signal_ts"] < MID]
        h2 = [t["net_r"] for t in tr if t["signal_ts"] >= MID]
        rng = random.Random(204000 + rid)
        win = np.where((df.index >= A) & (df.index < B))[0][:-12]
        cnt = int(((sig != 0) & (df.index >= A) & (df.index < B)).sum())
        dirs = [v for v in (1, -1) if v in sig] or [1]
        means = []
        for _ in range(1000):
            s = np.zeros(len(df), dtype=int)
            pick = rng.sample(list(win), min(cnt, len(win)))
            s[pick] = [rng.choice(dirs) for _ in pick]
            rr = [t["net_r"] for t in trade_list(df, idea, c["cost"], c["swap"], s) if A <= t["signal_ts"] < B]
            means.append(np.mean(rr) if rr else 0.0)
        p95 = float(np.percentile(means, 95))
        o_new = [t["net_r"] for t in trade_list(df, idea, c["cost"], c["swap"], sig) if P0 <= t["signal_ts"] < P1]
        o_px = [t["net_r"] for t in trade_list(paxg, idea, c["cost"], c["swap"], L.signals(paxg, idea))
                if P0 <= t["signal_ts"] < P1]
        row = {
            "n": len(r), "mean_r": round(m, 4), "p": round(p1(r), 5),
            "win": round(float(np.mean(np.array(r) > 0)), 3),
            "pf": round(float(sum(x for x in r if x > 0) / -sum(x for x in r if x < 0)), 2),
            "h1": round(float(np.mean(h1)), 4), "h2": round(float(np.mean(h2)), 4),
            "rand_mean": round(float(np.mean(means)), 4), "rand_p95": round(p95, 4),
            "by_year": {str(y): round(float(np.mean([t["net_r"] for t in tr if t["signal_ts"].year == y])), 3)
                        for y in range(2007, 2021) if any(t["signal_ts"].year == y for t in tr)},
            "oanda_2020_26": [len(o_new), round(float(np.mean(o_new)), 4)],
            "paxg_2020_26": [len(o_px), round(float(np.mean(o_px)), 4)],
        }
        row["prolaz"] = bool(row["n"] >= 100 and m > 0 and row["p"] < 0.0125 and row["h1"] > 0 and row["h2"] > 0
                             and m > p95)
        res[f"{f[4:]}-{rid}"] = row
        print(rid, json.dumps(row), flush=True)
    (O / "oanda204.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
