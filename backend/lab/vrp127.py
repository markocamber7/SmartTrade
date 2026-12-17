"""Krug 127: kratki 30-dnevni ATM straddle na indeksima, EURUSD, nafti i zlatu (CBOE vol indeksi, FRED)."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "vrp127"
ALPHA = 0.05 / 3
K_IV, COST, DAYS = 0.93, 0.0015, 30
PAIRS = {
    "NDX": ("indeksi", ("fred81", "NASDAQ100"), ("fred81", "VXNCLS")),
    "SPX": ("indeksi", ("fred81", "SP500"), ("fred81", "VIXCLS")),
    "DJIA": ("indeksi", ("fred102", "DJIA"), ("fred102", "VXDCLS")),
    "EUR": ("forex", ("fred73", "DEXUSEU"), ("fred102", "EVZCLS")),
    "WTI": ("robe", ("fred73", "DCOILWTICO"), ("fred102", "OVXCLS")),
    "GOLD": ("robe", None, ("fred102", "GVZCLS")),
}


def paxg() -> pd.Series:
    k = json.loads((Path(__file__).parent / "output" / "cot115" / "PAXGUSDT_1d.json").read_text())
    return pd.Series([float(x[4]) for x in k], index=pd.to_datetime([x[0] for x in k], unit="ms").normalize())


def trades(px: pd.Series, iv: pd.Series, mkt: str) -> list[dict]:
    df = pd.DataFrame({"px": px, "iv": iv}).dropna()
    out, i = [], 0
    idx = df.index
    while i < len(df):
        t0 = idx[i]
        j = idx.searchsorted(t0 + pd.Timedelta(days=DAYS))
        if j >= len(df):
            break
        s0, s1 = df.px.iloc[i], df.px.iloc[j]
        if (s0 > 5 or mkt != "WTI") and s1 > 0:
            sig = K_IV * df.iv.iloc[i] / 100
            prem = 0.8 * sig * np.sqrt((idx[j] - t0).days / 365)
            out.append({"mkt": mkt, "t": t0, "net": (prem - abs(s1 / s0 - 1) - COST) * 100, "prem": prem * 100})
        i = j
    return out


def judge(d: pd.DataFrame, mkts: list[str]) -> dict:
    d = d.sort_values("t")
    r = d["net"].to_numpy()
    s = stats(r)
    top3 = np.sort(r)[:-3]
    h = len(r) // 2
    yrs = d.groupby(d.t.dt.year)["net"].mean()
    eq = (1 + d["net"] / 100 / len(mkts)).cumprod()
    s.update(
        markets={m: round(float(d.loc[d.mkt == m, "net"].mean()), 3) for m in mkts},
        n_by=d.mkt.value_counts().to_dict(),
        halves=[round(float(r[:h].mean()), 3), round(float(r[h:].mean()), 3)],
        years_pos=f"{int((yrs > 0).sum())}/{len(yrs)}",
        without_top3=round(float(top3.mean()), 3),
        worst=round(float(r.min()), 2),
        worst_t=str(d.loc[d.net.idxmin(), "t"].date()),
        premium_mean=round(float(d.prem.mean()), 2),
        maxdd_approx_pct=round(float((eq / eq.cummax() - 1).min() * 100), 1),
    )
    s["checks"] = {
        "n>=40": s["n"] >= 40,
        "mean>0": s["mean_r"] > 0,
        "p<alpha": s["p"] < ALPHA,
        "all_markets>0": all(v > 0 for v in s["markets"].values()),
        "halves>0": min(s["halves"]) > 0,
        "years60": float((yrs > 0).mean()) >= 0.6,
        "no_top3>0": s["without_top3"] > 0,
    }
    s["checks"] = {k: bool(v) for k, v in s["checks"].items()}
    s["pass"] = all(s["checks"].values())
    return s


def main(scratch: str) -> None:
    sp = Path(scratch)
    rows = []
    for m, (_, pxs, ivs) in PAIRS.items():
        px = paxg() if pxs is None else read(sp / pxs[0], pxs[1])
        rows += trades(px, read(sp / ivs[0], ivs[1]), m)
    d = pd.DataFrame(rows)
    rep = {}
    for g in ("indeksi", "forex", "robe"):
        mk = [m for m, v in PAIRS.items() if v[0] == g]
        rep[g] = judge(d[d.mkt.isin(mk)], mk)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1])
