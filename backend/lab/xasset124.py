"""Krug 124: C1 Hau-Rey (dionice -> valute) i C2 presječni momentum država. Mjesečno, FRED."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "xasset124"
ALPHA = 0.025
IDX = {
    "NDX": ("fred81", "NASDAQ100"),
    "N225": ("fred92", "NIKKEI225"),
    **{c: ("fred100", f"NASDAQNQ{c}LC") for c in ("DE", "GB", "FR", "HK", "AU", "CA", "CH", "KR")},
}
# currency -> (fred dir, series, invert to get USD per unit, local indices, cost)
CUR = {
    "EUR": ("fred73", "DEXUSEU", False, ["DE", "FR"], 0.0002),
    "GBP": ("fred73", "DEXUSUK", False, ["GB"], 0.0002),
    "CHF": ("fred73", "DEXSZUS", True, ["CH"], 0.0002),
    "AUD": ("fred73", "DEXUSAL", False, ["AU"], 0.0002),
    "CAD": ("fred73", "DEXCAUS", True, ["CA"], 0.0002),
    "JPY": ("fred73", "DEXJPUS", True, ["N225"], 0.0002),
    "KRW": ("fred114", "DEXKOUS", True, ["KR"], 0.001),
}


def monthly(s: pd.Series) -> pd.Series:
    return s.resample("ME").last().dropna()


def summary(port: pd.Series, ctrl: np.ndarray) -> dict:
    h = len(port) // 2
    yrs = port.groupby(port.index.year).sum()
    return {
        "months": len(port),
        "mean_pct": round(port.mean() * 100, 4),
        "p": round(p_value_positive_mean(port.values), 4),
        "halves": [round(port.iloc[:h].mean() * 100, 4), round(port.iloc[h:].mean() * 100, 4)],
        "years_pos": f"{int((yrs > 0).sum())}/{len(yrs)}",
        "years_frac": float((yrs > 0).mean()),
        "ann_pct": round(port.mean() * 1200, 2),
        "sharpe": round(float(port.mean() / port.std() * np.sqrt(12)), 2),
        "ctrl_p95_pct": round(float(np.percentile(ctrl, 95)) * 100, 4),
    }


def c1(sp: Path, idx: dict) -> dict:
    ndx = idx["NDX"].pct_change()
    legs, rets = {}, {}
    for cur, (d, sid, inv, locs, cost) in CUR.items():
        s = read(sp / d, sid)
        usd = monthly(1 / s if inv else s)
        r = usd.pct_change()
        loc = pd.concat([idx[k].pct_change() for k in locs], axis=1).mean(axis=1)
        sig = -np.sign(loc - ndx)  # outperformance -> short the currency
        pos = sig.shift(1)
        turn = pos.diff().abs().fillna(pos.abs())
        df = pd.DataFrame({"r": r, "pos": pos, "net": pos * r - cost * turn}).loc["2007-01":"2026-11"].dropna()
        legs[cur], rets[cur] = df, df["net"]
    port = pd.concat(rets, axis=1).mean(axis=1).dropna()
    rng = np.random.default_rng(124)
    ctrl = []
    for _ in range(1000):
        cols = []
        for cur, df in legs.items():
            p = pd.Series(rng.choice([1.0, -1.0], len(df)), index=df.index)
            cols.append(p * df["r"] - CUR[cur][4] * p.diff().abs().fillna(1.0))
        ctrl.append(pd.concat(cols, axis=1).mean(axis=1).mean())
    out = summary(port, np.array(ctrl))
    out["currencies"] = {k: round(v.mean() * 100, 4) for k, v in rets.items()}
    out["checks"] = {
        "mean>0": out["mean_pct"] > 0,
        "p<alpha": out["p"] < ALPHA,
        "halves>0": min(out["halves"]) > 0,
        "years60": out["years_frac"] >= 0.6,
        "above_ctrl": out["mean_pct"] > out["ctrl_p95_pct"],
        "cur5of7": sum(v > 0 for v in out["currencies"].values()) >= 5,
    }
    out["pass"] = all(out["checks"].values())
    return out


def c2(idx: dict) -> dict:
    px = pd.concat(idx, axis=1).dropna()
    r = px.pct_change()
    mom = px.shift(1) / px.shift(12) - 1  # 12-1 months at end of month t
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    for t in px.index:
        m = mom.loc[t].dropna()
        if len(m) < 10:
            continue
        ranks = m.sort_values()
        w.loc[t, ranks.index[-3:]] = 1 / 3
        w.loc[t, ranks.index[:3]] = -1 / 3
    held = w.shift(1)
    turn = held.diff().abs().sum(axis=1)
    net = (held * r).sum(axis=1) - 0.0003 * turn
    port = net.loc["2014-01":"2026-11"]
    rng = np.random.default_rng(1242)
    rr = r.loc[port.index].to_numpy()
    ctrl = []
    for _ in range(1000):
        tot = []
        prev = np.zeros(rr.shape[1])
        for row in rr:
            perm = rng.permutation(rr.shape[1])
            ww = np.zeros(rr.shape[1])
            ww[perm[:3]], ww[perm[3:6]] = 1 / 3, -1 / 3
            tot.append(np.nansum(ww * row) - 0.0003 * np.abs(ww - prev).sum())
            prev = ww
        ctrl.append(np.mean(tot))
    out = summary(port, np.array(ctrl))
    out["checks"] = {
        "mean>0": out["mean_pct"] > 0,
        "p<alpha": out["p"] < ALPHA,
        "halves>0": min(out["halves"]) > 0,
        "years60": out["years_frac"] >= 0.6,
        "above_ctrl": out["mean_pct"] > out["ctrl_p95_pct"],
    }
    out["pass"] = all(out["checks"].values())
    return out


def main(scratch: str) -> None:
    sp = Path(scratch)
    idx = {k: monthly(read(sp / d, sid)) for k, (d, sid) in IDX.items()}
    rep = {"C1_hau_rey": c1(sp, idx), "C2_country_momentum": c2(idx)}
    for v in rep.values():
        v["checks"] = {k: bool(x) for k, x in v["checks"].items()}
        v["pass"] = bool(v["pass"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
