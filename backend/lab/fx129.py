"""Krug 129: K1 G10 carry s VIX filtrom, K2 trend dolarske košare (SMA200)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read
from lab.tsmom73 import FX, RATES

OUT = Path(__file__).parent / "output" / "fx129"
T0, T1 = "2013-01", "2026-11"
ALPHA = 0.025


def verdict(port: pd.Series, ctrl: np.ndarray) -> dict:
    h = len(port) // 2
    yrs = port.groupby(port.index.year).sum()
    rep = {
        "months": len(port),
        "mean_pct": round(port.mean() * 100, 4),
        "p": round(p_value_positive_mean(port.values), 4),
        "ann_pct": round(port.mean() * 1200, 2),
        "sharpe": round(float(port.mean() / port.std() * np.sqrt(12)), 2) if port.std() > 0 else 0.0,
        "halves": [round(port.iloc[:h].mean() * 100, 4), round(port.iloc[h:].mean() * 100, 4)],
        "years_pos": f"{int((yrs > 0).sum())}/{len(yrs)}",
        "ctrl_p95_pct": round(float(np.percentile(ctrl, 95)) * 100, 4),
    }
    rep["checks"] = {
        "mean>0": bool(rep["mean_pct"] > 0),
        "p<alpha": bool(rep["p"] < ALPHA),
        "halves>0": bool(min(rep["halves"]) > 0),
        "years60": bool((yrs > 0).mean() >= 0.6),
        "above_ctrl": bool(rep["mean_pct"] > rep["ctrl_p95_pct"]),
        "sharpe>0.3": bool(rep["sharpe"] > 0.3),
    }
    rep["pass"] = all(rep["checks"].values())
    return rep


def k1(sp: Path) -> dict:
    d = sp / "fred73"
    rates = pd.concat({c: read(d, s).resample("ME").last() for c, s in RATES.items()}, axis=1, sort=True) / 100
    spot = {}
    for cur, (sid, inv) in FX.items():
        s = read(d, sid)
        spot[cur] = (1 / s if inv else s).resample("ME").last().pct_change()
    spot["USD"] = pd.Series(0.0, index=rates.index)
    spot = pd.DataFrame(spot).reindex(rates.index)
    known = rates.shift(1)  # last month's published value
    excess = spot + (known.shift(1).sub(known["USD"].shift(1), axis=0)) / 12  # carry over month t at rate known at t-1
    w = pd.DataFrame(0.0, index=rates.index, columns=rates.columns)
    for t in rates.index:
        k = known.loc[t].dropna()
        if len(k) < 10:
            continue
        o = k.sort_values()
        w.loc[t, o.index[-3:]] = 1 / 3
        w.loc[t, o.index[:3]] = -1 / 3
    vix = read(sp / "fred81", "VIXCLS")
    calm = (vix < vix.rolling(252).median()).resample("ME").last().reindex(rates.index).fillna(False)
    wf = w.mul(calm.astype(float), axis=0)
    held = wf.shift(1)
    turn = held.diff().abs().sum(axis=1)
    raw = (held * excess[w.columns]).sum(axis=1)
    port = (raw - 0.0002 * turn).loc[T0:T1]
    # control: same carry book, held in random months with the same share of months
    full = (w.shift(1) * excess[w.columns]).sum(axis=1).loc[T0:T1]
    frac = float((held.abs().sum(axis=1) > 0).loc[T0:T1].mean())
    rng = np.random.default_rng(129)
    ctrl = [(full * (rng.random(len(full)) < frac)).mean() for _ in range(1000)]
    rep = verdict(port, np.array(ctrl))
    rep["share_invested"] = round(frac, 2)
    rep["info_unfiltered_carry_pct"] = round(full.mean() * 100, 4)
    return rep


def k2(sp: Path) -> dict:
    d = sp / "fred73"
    cols = {}
    for cur, (sid, inv) in FX.items():
        s = read(d, sid)
        cols[cur] = (1 / s if inv else s).pct_change()
    r = pd.DataFrame(cols).dropna(how="all").mean(axis=1)
    idx = (1 + r.fillna(0)).cumprod()
    pos = np.where(idx > idx.rolling(200).mean(), 1.0, -1.0)
    pos = pd.Series(pos, index=idx.index).where(idx.rolling(200).mean().notna()).shift(1)
    turn = pos.diff().abs().fillna(0)
    daily = (pos * r - 0.0002 * turn).dropna()
    port = (1 + daily).resample("ME").prod().sub(1).loc[T0:T1]
    mret = (1 + r).resample("ME").prod().sub(1).loc[T0:T1]
    rng = np.random.default_rng(1292)
    ctrl = [(rng.choice([1.0, -1.0], len(mret)) * mret.values).mean() for _ in range(1000)]
    return verdict(port, np.array(ctrl))


def main(scratch: str) -> None:
    sp = Path(scratch)
    rep = {"K1_carry_vix": k1(sp), "K2_dollar_trend": k2(sp)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
