"""Krug 203: currency value (PPP), value + momentum, 52-week high (FX and indices). Monthly long 3 / short 3.

PYTHONPATH=. python -m lab.value203 <scratchpad>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from lab import hunt138 as HB
from lab import tsmom73 as T

OUT = Path(__file__).parent / "output" / "value203.json"
CUR = ["EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "SEK", "NOK"]
IDX = ["NDX", "NIKKEI", "AU", "CA", "CH", "DE", "FR", "GB", "HK", "KR"]
CPI = {
    "US": ("CPIAUCSL", 3), "EUR": ("CP0000EZ19M086NEST", 3), "GBP": ("GBRCPIALLMINMEI", 3),
    "JPY": ("JPNCPIALLMINMEI", 3), "CHF": ("CHECPIALLMINMEI", 3), "CAD": ("CANCPIALLMINMEI", 3),
    "AUD": ("AUSCPIALLQINMEI", 6), "NZD": ("NZLCPIALLQINMEI", 6), "SEK": ("SWECPIALLMINMEI", 3),
    "NOK": ("NORCPIALLMINMEI", 3),
}
END = "2026-11-30"


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def cpi(d: Path, sid: str, lag: int, idx: pd.DatetimeIndex) -> pd.Series:
    """Monthly log CPI known at each month end: publication lag, then extended by the last 12-month inflation."""
    s = np.log(T._read(d, sid))
    s.index = pd.DatetimeIndex(s.index).to_period("M").to_timestamp("M")
    s = s.resample("ME").last().ffill()
    s.index = s.index + pd.offsets.MonthEnd(lag)
    infl = (s.iloc[-1] - s.iloc[-13]) / 12
    ext = pd.Series(
        [s.iloc[-1] + infl * k for k in range(1, len(idx) + 1)],
        index=pd.date_range(s.index[-1] + pd.offsets.MonthEnd(1), periods=len(idx), freq="ME"),
    )
    return pd.concat([s, ext]).reindex(idx).ffill()


def book(scores: pd.DataFrame, ret: pd.DataFrame, names: list[str], cost: float, start: int) -> pd.Series:
    w_prev = pd.Series(0.0, index=names)
    out = {}
    for t in range(start, len(scores) - 1):
        sc = scores.iloc[t].dropna()
        if len(sc) < 7:
            continue
        o = sc.sort_values()
        w = pd.Series(0.0, index=names)
        w[o.index[-3:]] = 1 / 3
        w[o.index[:3]] = -1 / 3
        nxt = ret.iloc[t + 1].reindex(names).fillna(0.0)
        out[scores.index[t + 1]] = float((w * nxt).sum() - cost * (w - w_prev).abs().sum())
        w_prev = w
    return pd.Series(out)


def stats(s: pd.Series, pub: str) -> dict:
    r = s.to_numpy()
    n = len(r)
    eq = (1 + s).cumprod()
    row = {
        "months": n,
        "first": str(s.index[0].date()),
        "mean_month_pct": round(float(r.mean() * 100), 4),
        "p": round(p1(r), 5),
        "half1_pct": round(float(r[: n // 2].mean() * 100), 4),
        "half2_pct": round(float(r[n // 2 :].mean() * 100), 4),
        "post_pub_pct": round(float(s[s.index >= pub].mean() * 100), 4),
        "ann_pct": round(float((eq.iloc[-1] ** (12 / n) - 1) * 100), 2),
        "sharpe": round(float(r.mean() / r.std(ddof=1) * math.sqrt(12)), 2),
        "max_dd_pct": round(float((eq / eq.cummax() - 1).min() * 100), 1),
    }
    row["prolaz"] = bool(
        row["mean_month_pct"] > 0 and row["p"] < 0.05 / 4 and row["half1_pct"] > 0 and row["half2_pct"] > 0
        and row["post_pub_pct"] > 0
    )
    return row


def high52(daily: pd.DataFrame, me: pd.DatetimeIndex) -> pd.DataFrame:
    ratio = daily / daily.rolling(252, min_periods=240).max()
    return ratio.resample("ME").last().reindex(me)


def main() -> None:
    sp = Path(sys.argv[1])
    px, _ = T.load(sp / "fred73")
    fx_d = pd.DataFrame({c: px[c] for c in CUR})
    fx_d.index = pd.DatetimeIndex(fx_d.index).tz_localize(None)
    fx_d = fx_d.loc[:END]
    m = fx_d.resample("ME").last()
    ret = m.pct_change()
    us = cpi(sp / "fred203", CPI["US"][0], CPI["US"][1], m.index)
    q = pd.DataFrame({c: np.log(m[c]) + cpi(sp / "fred203", *CPI[c], m.index) - us for c in CUR})
    val = -(q - q.shift(60))
    mom = np.log(m.shift(1) / m.shift(12))
    vm = (val.rank(axis=1) + mom.rank(axis=1)) / 2
    vm[val.isna() | mom.isna()] = np.nan
    res = {
        "V": stats(book(val, ret, CUR, 0.0002, 61), "2013-07-01"),
        "VM": stats(book(vm, ret, CUR, 0.0002, 61), "2013-07-01"),
        "HF": stats(book(high52(fx_d, m.index), ret, CUR, 0.0002, 13), "2004-10-01"),
    }
    ix = HB.data(sp, "indeksi")
    ix_d = pd.DataFrame({k: ix[k]["close"] for k in IDX})
    ix_d.index = pd.DatetimeIndex(ix_d.index).tz_localize(None)
    ix_d = ix_d.loc[:END].ffill(limit=5)
    mi = ix_d.resample("ME").last()
    res["HI"] = stats(book(high52(ix_d, mi.index), mi.pct_change(), IDX, 0.0005, 13), "2004-10-01")
    for k, v in res.items():
        print(k, json.dumps(v), flush=True)
    OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
