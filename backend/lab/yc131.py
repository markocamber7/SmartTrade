"""Krug 131: Y1 promjena kratke stope, Y2 nagib krivulje -> presječni FX portfelj (10 valuta)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.fx129 import T0, T1, verdict
from lab.rsi81 import read
from lab.tsmom73 import FX, RATES

OUT = Path(__file__).parent / "output" / "yc131"
LONG = {
    c: f"IRLTLT01{k}M156N"
    for c, k in {
        "USD": "US",
        "EUR": "EZ",
        "GBP": "GB",
        "JPY": "JP",
        "CHF": "CH",
        "CAD": "CA",
        "AUD": "AU",
        "NZD": "NZ",
        "SEK": "SE",
        "NOK": "NO",
    }.items()
}


def book(score: pd.DataFrame, excess: pd.DataFrame, seed: int) -> dict:
    w = pd.DataFrame(0.0, index=score.index, columns=score.columns)
    for t in score.index:
        k = score.loc[t].dropna()
        if len(k) < 10:
            continue
        o = k.sort_values()
        w.loc[t, o.index[-3:]] = 1 / 3
        w.loc[t, o.index[:3]] = -1 / 3
    held = w.shift(1)
    port = ((held * excess).sum(axis=1) - 0.0002 * held.diff().abs().sum(axis=1)).loc[T0:T1]
    ex = excess.loc[port.index].to_numpy()
    rng = np.random.default_rng(seed)
    ctrl = []
    for _ in range(1000):
        tot = []
        for row in ex:
            p = rng.permutation(len(row))
            ww = np.zeros(len(row))
            ww[p[:3]], ww[p[3:6]] = 1 / 3, -1 / 3
            tot.append(np.nansum(ww * row))
        ctrl.append(np.mean(tot) - 0.0002 * 1.5)  # approx turnover of a random book
    return verdict(port, np.array(ctrl))


def main(scratch: str) -> None:
    sp = Path(scratch)
    d = sp / "fred73"
    short = pd.concat({c: read(d, s).resample("ME").last() for c, s in RATES.items()}, axis=1, sort=True) / 100
    long = pd.concat({c: read(sp / "fred131", s).resample("ME").last() for c, s in LONG.items()}, axis=1, sort=True)
    long = (long / 100).reindex(short.index).ffill(limit=3)
    spot = {
        c: ((1 / read(d, sid)) if inv else read(d, sid)).resample("ME").last().pct_change()
        for c, (sid, inv) in FX.items()
    }
    spot["USD"] = pd.Series(0.0, index=short.index)
    spot = pd.DataFrame(spot).reindex(short.index)[short.columns]
    known = short.shift(1)
    excess = spot + known.shift(1).sub(known["USD"].shift(1), axis=0) / 12
    y1 = known - known.shift(3)
    y2 = -(long.shift(1) - known)  # low slope ranks high
    rep = {"Y1_rate_change": book(y1, excess, 131), "Y2_flat_curve": book(y2, excess, 1312)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
