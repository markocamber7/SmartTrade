"""Krug 209: FX intraday seasonality (Breedon & Ranaldo 2013) on OANDA H1 2005-2026.

PYTHONPATH=. python -m lab.fxtod209
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

O = Path(__file__).parent / "output"
# pair: (+1 if price = USD per foreign unit else -1, home window of the foreign currency)
PAIRS = {"EURUSD": (1, "EU"), "GBPUSD": (1, "EU"), "USDCHF": (-1, "EU"),
         "USDJPY": (-1, "AS"), "AUDUSD": (1, "AS"), "NZDUSD": (1, "AS")}
WIN = {"EU": (7, 12), "US": (16, 21), "AS": (23, 6)}
COST, SWAP = 0.00016, 0.0001
A, MID, PUB, B = (pd.Timestamp(x, tz="UTC") for x in ("2005-01-01", "2016-01-01", "2013-07-01", "2026-12-01"))


def windows(h: pd.DataFrame, start: int, end: int) -> pd.DataFrame:
    """One row per window: open of the first H1 bar at `start`, close of the last bar before `end`."""
    hr = h.index.hour
    key = h.index.floor("D")
    if start > end:  # crosses midnight: assign the evening part to the next day
        key = key.where(hr < start, key + pd.Timedelta(days=1))
        m = (hr >= start) | (hr < end)
    else:
        m = (hr >= start) & (hr < end)
    g = h[m].groupby(key[m])
    first_hr = g.apply(lambda x: x.index[0].hour)
    out = pd.DataFrame({"open": g["open"].first(), "close": g["close"].last(), "first": first_hr, "n": g.size()})
    out = out[(out["first"] == start) & (out["n"] >= (end - start) % 24 - 1)]
    return out


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def main() -> None:
    rows = []
    for pair, (sgn, home) in PAIRS.items():
        h = pd.read_pickle(O / "hunt205" / f"{pair}_H1.pkl")
        h = h[(h.index >= A - pd.Timedelta(days=1)) & (h.index < B) & (h.index.weekday < 5)]
        for win, fdir in ((home, -1), ("US", 1)):
            s, e = WIN[win]
            w = windows(h, s, e)
            d = sgn * fdir  # direction in pair price terms
            gross = d * (w["close"] / w["open"] - 1)
            cost = COST + (SWAP if s > e else 0.0)
            for ts, g in gross.items():
                if A <= ts < B:
                    rows.append((ts, pair, win, float(g), float(g) - cost))
    df = pd.DataFrame(rows, columns=["ts", "pair", "win", "gross", "net"])
    r = df["net"].to_numpy()
    years = (B - A).days / 365.25
    res = {
        "n": len(r), "mean_pct": round(float(r.mean() * 100), 5), "p": round(p1(r), 6),
        "gross_pct": round(float(df["gross"].mean() * 100), 5),
        "h1_pct": round(float(df[df.ts < MID]["net"].mean() * 100), 5),
        "h2_pct": round(float(df[df.ts >= MID]["net"].mean() * 100), 5),
        "post_pub_pct": round(float(df[df.ts >= PUB]["net"].mean() * 100), 5),
        "po_paru_pct": {k: round(float(v * 100), 5) for k, v in df.groupby("pair")["net"].mean().items()},
        "po_prozoru_bruto_pct": {k: round(float(v * 100), 5) for k, v in df.groupby("win")["gross"].mean().items()},
        "god_pct_po_paru_1x": round(float(df["net"].sum() / 6 / years * 100), 2),
    }
    res["prolaz"] = bool(
        res["n"] >= 1000 and res["mean_pct"] > 0 and res["p"] < 0.05 and res["h1_pct"] > 0 and res["h2_pct"] > 0
        and res["post_pub_pct"] > 0 and sum(v > 0 for v in res["po_paru_pct"].values()) >= 5
    )
    print(json.dumps(res, indent=1))
    (O / "fxtod209.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
