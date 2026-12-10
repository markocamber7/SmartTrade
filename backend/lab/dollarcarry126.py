"""Krug 126: dollar carry (Lustig, Roussanov, Verdelhan 2014) nakon objave."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read
from lab.tsmom73 import FX, RATES

OUT = Path(__file__).parent / "output" / "dollarcarry126"


def main(scratch: str) -> None:
    d = Path(scratch) / "fred73"
    rates = pd.concat({c: read(d, sid).resample("ME").last() for c, sid in RATES.items()}, axis=1, sort=True) / 100
    legs = {}
    for cur, (sid, inv) in FX.items():
        s = read(d, sid)
        usd = (1 / s if inv else s).resample("ME").last()
        legs[cur] = usd.pct_change() + (rates[cur].shift(1) - rates["USD"].shift(1)) / 12
    basket = pd.concat(legs, axis=1, sort=True).mean(axis=1)
    sig = np.sign(rates[list(FX)].mean(axis=1) - rates["USD"]).shift(1)  # last month's published value
    pos = sig.shift(1)  # decided at end of month t, held in t+1
    turn = pos.diff().abs().fillna(pos.abs())
    df = pd.DataFrame({"r": basket, "pos": pos, "net": pos * basket - 0.0002 * turn}).loc["2014-01":"2026-11"].dropna()
    port = df["net"]
    h = len(port) // 2
    yrs = port.groupby(port.index.year).sum()
    rng = np.random.default_rng(126)
    ctrl = [(rng.choice([1.0, -1.0], len(df)) * df["r"].to_numpy()).mean() for _ in range(1000)]
    rep = {
        "months": len(port),
        "mean_pct": round(port.mean() * 100, 4),
        "p": round(p_value_positive_mean(port.values), 4),
        "ann_pct": round(port.mean() * 1200, 2),
        "sharpe": round(float(port.mean() / port.std() * np.sqrt(12)), 2),
        "halves": [round(port.iloc[:h].mean() * 100, 4), round(port.iloc[h:].mean() * 100, 4)],
        "years": {int(y): round(v * 100, 2) for y, v in yrs.items()},
        "long_share": round(float((df["pos"] > 0).mean()), 2),
        "ctrl_p95_pct": round(float(np.percentile(ctrl, 95)) * 100, 4),
        "info_long_only_pct": round(df["r"].mean() * 100, 4),
    }
    rep["checks"] = {
        "mean>0": bool(rep["mean_pct"] > 0),
        "p<0.05": bool(rep["p"] < 0.05),
        "halves>0": bool(min(rep["halves"]) > 0),
        "years60": bool((yrs > 0).mean() >= 0.6),
        "above_ctrl": bool(rep["mean_pct"] > rep["ctrl_p95_pct"]),
    }
    rep["pass"] = all(rep["checks"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
