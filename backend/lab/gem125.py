"""Krug 125: Antonacci GEM (dual momentum) nakon objave."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab.bond106 import MATURITY, monthly_excess
from lab.rsi81 import read
from lab.volman122 import boot_p, maxdd, sharpe

OUT = Path(__file__).parent / "output" / "gem125"
COST = 0.0005


def main(scratch: str) -> None:
    sp = Path(scratch)
    me = lambda s: s.resample("ME").last().dropna()  # noqa: E731
    ndx = me(read(sp / "fred81", "NASDAQ100"))
    intl = pd.concat(
        {
            c: me(read(sp / "fred100", f"NASDAQNQ{c}LC")).pct_change()
            for c in ("DE", "GB", "FR", "HK", "AU", "CA", "CH", "KR")
        },
        axis=1,
        sort=True,
    ).mean(axis=1)
    bill_d = read(sp / "fred106", "DTB3")
    bill = (bill_d.resample("ME").last() / 1200).reindex(ndx.index).ffill()
    bond = monthly_excess(read(sp / "fred106", "DGS10"), bill_d, MATURITY["DGS10"]).reindex(ndx.index) + bill
    r = pd.DataFrame({"US": ndx.pct_change(), "INTL": intl.reindex(ndx.index), "BOND": bond, "BILL": bill}).dropna()
    m12 = (1 + r).rolling(12).apply(np.prod, raw=True) - 1
    choice = pd.Series(index=r.index, dtype=object)
    for t in r.index:
        if m12.loc[t].isna().any():
            continue
        if m12.loc[t, "US"] > m12.loc[t, "BILL"]:
            choice[t] = "US" if m12.loc[t, "US"] >= m12.loc[t, "INTL"] else "INTL"
        else:
            choice[t] = "BOND"
    held = choice.shift(1)
    gem = pd.Series([r.loc[t, h] if isinstance(h, str) else np.nan for t, h in held.items()], index=r.index)
    gem -= COST * (held != held.shift(1)).astype(float)
    df = pd.DataFrame({"gem": gem, "bh": r["US"], "held": held}).loc["2014-06":"2026-11"].dropna()
    h = len(df) // 2
    rep = {
        "months": len(df),
        "sharpe_gem": round(sharpe(df.gem), 3),
        "sharpe_bh": round(sharpe(df.bh), 3),
        "ann_gem_pct": round(df.gem.mean() * 1200, 2),
        "ann_bh_pct": round(df.bh.mean() * 1200, 2),
        "p": boot_p(df.gem.values, df.bh.values),
        "maxdd_gem": round(maxdd(df.gem), 3),
        "maxdd_bh": round(maxdd(df.bh), 3),
        "halves": [
            round(sharpe(df.gem.iloc[:h]) - sharpe(df.bh.iloc[:h]), 3),
            round(sharpe(df.gem.iloc[h:]) - sharpe(df.bh.iloc[h:]), 3),
        ],
        "time_in": df.held.value_counts(normalize=True).round(2).to_dict(),
    }
    rep["checks"] = {
        "sharpe>bh": bool(rep["sharpe_gem"] > rep["sharpe_bh"]),
        "p<0.05": bool(rep["p"] < 0.05),
        "dd_better": bool(rep["maxdd_gem"] > rep["maxdd_bh"]),
        "halves>0": bool(min(rep["halves"]) > 0),
    }
    rep["pass"] = all(rep["checks"].values())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
