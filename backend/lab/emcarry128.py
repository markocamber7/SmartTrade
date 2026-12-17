"""Krug 128: carry valuta u razvoju (MXN, ZAR, KRW) nakon objave."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "emcarry128"
CUR = {  # currency -> (dir, fx series quoted per USD, rate series)
    "MXN": ("fred128", "DEXMXUS", "IR3TIB01MXM156N"),
    "ZAR": ("fred128", "DEXSFUS", "IR3TIB01ZAM156N"),
    "KRW": ("fred114", "DEXKOUS", "IR3TIB01KRM156N"),
}


def main(scratch: str) -> None:
    sp = Path(scratch)
    us = read(sp / "fred73", "IR3TIB01USM156N").resample("ME").last() / 100
    legs = {}
    for cur, (d, fx, ir) in CUR.items():
        usd = (1 / read(sp / d, fx)).resample("ME").last()
        rate = read(sp / "fred128", ir).resample("ME").last().reindex(usd.index).ffill() / 100
        diff = (rate - us.reindex(usd.index).ffill()).shift(1)  # last month's published value
        r = usd.pct_change() + diff.shift(1) / 12  # carry earned over month t+1 at the rate known at t
        pos = np.sign(diff).shift(1)
        turn = pos.diff().abs().fillna(pos.abs())
        legs[cur] = (pos * r - 0.0005 * turn - 0.0002).loc["2014-01":"2026-11"].dropna()
    port = pd.concat(legs, axis=1, sort=True).mean(axis=1).dropna()
    h = len(port) // 2
    yrs = port.groupby(port.index.year).sum()
    rep = {
        "months": len(port),
        "mean_pct": round(port.mean() * 100, 4),
        "p": round(p_value_positive_mean(port.values), 4),
        "ann_pct": round(port.mean() * 1200, 2),
        "sharpe": round(float(port.mean() / port.std() * np.sqrt(12)), 2),
        "currencies": {k: round(v.mean() * 100, 4) for k, v in legs.items()},
        "halves": [round(port.iloc[:h].mean() * 100, 4), round(port.iloc[h:].mean() * 100, 4)],
        "years": {int(y): round(v * 100, 1) for y, v in yrs.items()},
        "worst_month_pct": round(port.min() * 100, 2),
    }
    rep["checks"] = {
        "mean>0": bool(rep["mean_pct"] > 0),
        "p<0.05": bool(rep["p"] < 0.05),
        "cur2of3": bool(sum(v > 0 for v in rep["currencies"].values()) >= 2),
        "halves>0": bool(min(rep["halves"]) > 0),
        "years60": bool((yrs > 0).mean() >= 0.6),
        "sharpe>0.3": bool(rep["sharpe"] > 0.3),
    }
    rep["pass"] = all(rep["checks"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
