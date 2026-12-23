"""Krug 134: walk-forward ridge model na dnevnim G10 valutama (panel)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read
from lab.tsmom73 import FX, RATES

OUT = Path(__file__).parent / "output" / "fxml134"
COST = 0.0002


def panel(sp: Path) -> pd.DataFrame:
    d = sp / "fred73"
    vix = read(sp / "fred81", "VIXCLS")
    ndx = read(sp / "fred81", "NASDAQ100")
    wti = read(d, "DCOILWTICO")
    wti = wti[wti > 5]
    rates = pd.concat({c: read(d, s).resample("ME").last() for c, s in RATES.items()}, axis=1, sort=True) / 100
    known = rates.shift(1)
    frames = []
    for cur, (sid, inv) in FX.items():
        s = read(d, sid)
        px = 1 / s if inv else s
        r = px.pct_change()
        f = pd.DataFrame(index=px.index)
        for n in (1, 5, 20, 60):
            f[f"r{n}"] = px.pct_change(n)
        diff = (known[cur] - known["USD"]).reindex(f.index, method="ffill")
        f["carry"] = diff
        f["dcarry"] = (known[cur] - known["USD"]).diff(3).reindex(f.index, method="ffill")
        # equity/vol/oil closes of day t-1 are known before noon t (FX row t)
        f["vix"] = vix.reindex(f.index, method="ffill").shift(1)
        f["dvix"] = vix.diff(5).reindex(f.index, method="ffill").shift(1)
        f["ndx1"] = ndx.pct_change().reindex(f.index, method="ffill").shift(1)
        f["ndx5"] = ndx.pct_change(5).reindex(f.index, method="ffill").shift(1)
        f["wti5"] = wti.pct_change(5).reindex(f.index, method="ffill").shift(1)
        for k in range(4):
            f[f"dow{k}"] = (f.index.dayofweek == k).astype(float)
        f["y"] = r.shift(-1)  # noon t -> noon t+1
        f["cur"] = cur
        frames.append(f)
    return pd.concat(frames).dropna(subset=["y"])


def main(scratch: str) -> None:
    p = panel(Path(scratch))
    feats = [c for c in p.columns if c not in ("y", "cur")]
    p = p.dropna(subset=feats)
    p = p[p.index >= "2000-01-01"]
    preds = []
    for year in range(2013, 2027):
        tr = p[p.index < f"{year}-01-01"]
        te = p[(p.index >= f"{year}-01-01") & (p.index < f"{year + 1}-01-01")]
        if te.empty:
            continue
        mu, sd = tr[feats].mean(), tr[feats].std().replace(0, 1)
        X = ((tr[feats] - mu) / sd).to_numpy()
        y = tr["y"].to_numpy()
        lam = 10 * len(X) * 1e-3
        beta = np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ (y - y.mean()))
        thr = np.percentile(np.abs(X @ beta), 20)
        pr = ((te[feats] - mu) / sd).to_numpy() @ beta
        preds.append(
            pd.DataFrame(
                {"cur": te["cur"], "y": te["y"], "pos": np.where(np.abs(pr) > thr, np.sign(pr), 0.0)}, index=te.index
            )
        )
    q = pd.concat(preds)
    legs = {}
    for cur, g in q.groupby("cur"):
        g = g.sort_index()
        turn = g["pos"].diff().abs().fillna(g["pos"].abs())
        legs[cur] = (g["pos"] * g["y"] - COST * turn).loc[:"2026-11-30"]
    daily = pd.concat(legs, axis=1).mean(axis=1).dropna()
    port = (1 + daily).resample("ME").prod().sub(1)
    h = len(port) // 2
    yrs = port.groupby(port.index.year).sum()
    rep = {
        "months": len(port),
        "mean_pct": round(port.mean() * 100, 4),
        "p": round(p_value_positive_mean(port.values), 4),
        "ann_pct": round(port.mean() * 1200, 2),
        "sharpe": round(float(port.mean() / port.std() * np.sqrt(12)), 2),
        "halves": [round(port.iloc[:h].mean() * 100, 4), round(port.iloc[h:].mean() * 100, 4)],
        "years_pos": f"{int((yrs > 0).sum())}/{len(yrs)}",
        "currencies": {k: round(v.mean() * 2520, 2) for k, v in legs.items()},  # % per year approx
        "hit_rate": round(float(((q.pos * q.y) > 0).sum() / (q.pos != 0).sum()), 4),
    }
    rep["checks"] = {
        "mean>0": bool(rep["mean_pct"] > 0),
        "p<0.05": bool(rep["p"] < 0.05),
        "halves>0": bool(min(rep["halves"]) > 0),
        "years60": bool((yrs > 0).mean() >= 0.6),
        "sharpe>0.3": bool(rep["sharpe"] > 0.3),
        "cur6of9": bool(sum(v > 0 for v in rep["currencies"].values()) >= 6),
    }
    rep["pass"] = all(rep["checks"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
