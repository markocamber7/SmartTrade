"""Round 118: volatility risk premium — short 30-day ATM straddle on BTC/ETH approximated from Deribit DVOL.

PYTHONPATH=. python -m lab.vrp118 <dvol101_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats

OUT = Path(__file__).resolve().parent / "output" / "vrp118"
DATA = Path(__file__).resolve().parent / "output" / "survivor51" / "d"
DAYS, SKEW, COST = 30, 2.0, 0.0020
START, END = pd.Timestamp("2021-04-01"), pd.Timestamp("2026-11-30")
ALPHA = 0.025


def frame(d: Path, coin: str) -> pd.DataFrame:
    v = json.loads((d / f"{coin}_all.json").read_text())
    dv = pd.Series([x[4] for x in v], index=pd.to_datetime([x[0] for x in v], unit="ms").normalize())
    px = pd.read_pickle(DATA / f"{coin}USDT.pkl")["close"]
    px.index = px.index.tz_localize(None).normalize()
    df = pd.DataFrame({"px": px, "dvol": dv[~dv.index.duplicated()]}).dropna()
    lr = np.log(df.px).diff()
    df["rv30"] = lr.rolling(30).std() * np.sqrt(365) * 100
    return df


def trade(df: pd.DataFrame, i: int) -> dict[str, Any] | None:
    j = i + DAYS
    if j >= len(df) or (df.index[j] - df.index[i]).days != DAYS:
        return None
    s0, s1 = df.px.iloc[i], df.px.iloc[j]
    sig = max(df.dvol.iloc[i] - SKEW, 1.0) / 100
    prem = 0.8 * sig * np.sqrt(DAYS / 365)
    pay = abs(s1 / s0 - 1)
    return {"t": df.index[i], "net": prem - pay - COST, "prem": prem, "pay": pay}


def run(d: Path) -> dict[str, Any]:
    res: dict[str, Any] = {"round": 118}
    allv: dict[str, list] = {"V1": [], "V2": [], "daily": []}
    for coin in ("BTC", "ETH"):
        df = frame(d, coin)
        idx = np.where((df.index >= START) & (df.index <= END))[0]
        i = idx[0]
        while i <= idx[-1]:
            tr = trade(df, i)
            if tr:
                allv["V1"].append({**tr, "coin": coin})
                if df.dvol.iloc[i] - SKEW > df.rv30.iloc[i]:
                    allv["V2"].append({**tr, "coin": coin})
            i += DAYS
        for i in idx:
            tr = trade(df, i)
            if tr:
                allv["daily"].append({**tr, "coin": coin})
    for k, rows in allv.items():
        tr = pd.DataFrame(rows).sort_values("t").reset_index(drop=True)
        st = stats(tr.net.to_numpy())
        h = len(tr) // 2
        yrs = tr.groupby(tr.t.dt.year).net.mean()
        coins = tr.groupby("coin").net.mean()
        top3 = np.sort(tr.net.to_numpy())[:-3]
        r = {
            "n": st["n"],
            "mean_pct": float(tr.net.mean() * 100),
            "p": st["p"],
            "win": st["win"],
            "pf": st["pf"],
            "avg_premium_pct": float(tr.prem.mean() * 100),
            "avg_payoff_pct": float(tr.pay.mean() * 100),
            "worst_pct": float(tr.net.min() * 100),
            "worst_date": str(tr.t.iloc[int(tr.net.idxmin())].date()),
            "halves_pct": [float(tr.net.iloc[:h].mean() * 100), float(tr.net.iloc[h:].mean() * 100)],
            "coins_pct": {c: round(float(v) * 100, 3) for c, v in coins.items()},
            "years_pct": {int(y): round(float(v) * 100, 3) for y, v in yrs.items()},
            "without_top3_pct": float(top3.mean() * 100),
        }
        if k != "daily":
            r["passed"] = bool(
                r["n"] >= 60
                and r["mean_pct"] > 0
                and r["p"] < ALPHA
                and (coins > 0).all()
                and min(r["halves_pct"]) > 0
                and (yrs > 0).sum() >= 4
                and r["without_top3_pct"] > 0
            )
        res[k] = r
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1, default=str))
