"""Krug 145: prodaja 30-dnevnog ATM puta na indeksima (= pokriveni call), model premije kao krug 127."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "putwrite145"
DAYS = 30
PAIRS = {
    "NDX": (("fred81", "NASDAQ100"), ("fred81", "VXNCLS")),
    "SPX": (("fred81", "SP500"), ("fred81", "VIXCLS")),
    "DJIA": (("fred102", "DJIA"), ("fred102", "VXDCLS")),
}


def cycles(px: pd.Series, iv: pd.Series, mkt: str, k_iv: float, cost: float) -> list[dict]:
    df = pd.DataFrame({"px": px, "iv": iv}).dropna()
    out, i, idx = [], 0, df.index
    while i < len(df):
        t0 = idx[i]
        j = idx.searchsorted(t0 + pd.Timedelta(days=DAYS))
        if j >= len(df):
            break
        r = df.px.iloc[j] / df.px.iloc[i] - 1
        prem = 0.4 * k_iv * df.iv.iloc[i] / 100 * np.sqrt((idx[j] - t0).days / 365)
        out.append({"mkt": mkt, "t": t0, "net": (prem - max(0.0, -r) - cost) * 100, "bh": r * 100, "prem": prem * 100})
        i = j
    return out


def run(sp: Path, k_iv: float, cost: float) -> pd.DataFrame:
    rows = []
    for m, ((d1, s1), (d2, s2)) in PAIRS.items():
        rows += cycles(read(sp / d1, s1), read(sp / d2, s2), m, k_iv, cost)
    return pd.DataFrame(rows).sort_values("t")


def sharpe(x: np.ndarray) -> float:
    return float(x.mean() / x.std()) if x.std() > 0 else 0.0


def main(scratch: str) -> None:
    sp = Path(scratch)
    d = run(sp, 0.93, 0.0010)
    r = d["net"].to_numpy()
    s = stats(r)
    h = len(r) // 2
    yrs = d.groupby(d.t.dt.year)["net"].mean()
    rob = run(sp, 0.90, 0.0015)["net"].mean()
    eq = (1 + d["net"] / 100 / 3).cumprod()
    s.update(
        markets={m: float(d.loc[d.mkt == m, "net"].mean()) for m in PAIRS},
        bh_markets={m: float(d.loc[d.mkt == m, "bh"].mean()) for m in PAIRS},
        halves=[float(r[:h].mean()), float(r[h:].mean())],
        years_pos=f"{int((yrs > 0).sum())}/{len(yrs)}",
        without_top3=float(np.sort(r)[:-3].mean()),
        worst=float(r.min()),
        worst_t=str(d.loc[d.net.idxmin(), "t"]),
        sharpe=sharpe(r),
        sharpe_bh=sharpe(d["bh"].to_numpy()),
        robust_mean=float(rob),
        premium_mean=float(d.prem.mean()),
        maxdd_pct=float((eq / eq.cummax() - 1).min() * 100),
    )
    s["checks"] = {
        "n>=40": s["n"] >= 40,
        "mean>0": s["mean_r"] > 0,
        "p<0.05": s["p"] < 0.05,
        "markets>0": min(s["markets"].values()) > 0,
        "halves>0": min(s["halves"]) > 0,
        "years60": float((yrs > 0).mean()) >= 0.6,
        "no_top3>0": s["without_top3"] > 0,
        "sharpe>bh": s["sharpe"] > s["sharpe_bh"],
        "robust>0": rob > 0,
    }
    s["pass"] = all(s["checks"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(s, indent=1, default=float))
    print(json.dumps(s, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
