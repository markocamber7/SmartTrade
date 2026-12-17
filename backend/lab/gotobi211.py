"""Krug 211: USD/JPY gotobi / Tokyo 9:55 fix on OANDA M5, 2005-2026.

PYTHONPATH=. python -m lab.gotobi211 <usdjpy_m5.csv>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.costs import COSTS

O = Path(__file__).parent / "output"
A, MID, PUB, B = (pd.Timestamp(x) for x in ("2005-01-01", "2016-01-01", "2017-07-01", "2026-12-01"))


def gotobi_days(days: pd.DatetimeIndex) -> set[pd.Timestamp]:
    """Business days (Mon-Fri) that are gotobi: day % 5 == 0 or last business day; weekend -> previous Friday."""
    bdays = pd.bdate_range(days.min(), days.max())
    out = set()
    for d in pd.date_range(days.min(), days.max()):
        if d.day % 5 == 0:
            x = d
            while x.weekday() >= 5:
                x -= pd.Timedelta(days=1)
            out.add(x)
    for _, g in pd.Series(bdays, index=bdays).groupby([bdays.year, bdays.month]):
        out.add(g.iloc[-1])
    return out


def p1(x: np.ndarray) -> float:
    z = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def summary(r: pd.Series) -> dict:
    x = r.to_numpy()
    return {
        "n": len(x), "mean_pips": round(float(x.mean()), 3), "p": round(p1(x), 6) if len(x) > 2 else None,
        "h1": round(float(r[r.index < MID].mean()), 3), "h2": round(float(r[r.index >= MID].mean()), 3),
        "post_pub": round(float(r[r.index >= PUB].mean()), 3),
    }


def main() -> None:
    raw = pd.read_csv(sys.argv[1])
    ts = pd.DatetimeIndex(pd.to_datetime(raw.pop("time"), unit="s", utc=True))
    m5 = raw.set_index(ts.tz_convert("Asia/Tokyo").tz_localize(None))
    m5 = m5[~m5.index.duplicated()].sort_index()
    m5 = m5[(m5.index >= A) & (m5.index < B)]
    day = m5.index.normalize()
    hm = m5.index.hour * 60 + m5.index.minute
    o = m5["open"].where(hm == 8 * 60).groupby(day).first()
    pre_c = m5["close"].where(hm == 9 * 60 + 50).groupby(day).first()
    post_o = m5["open"].where(hm == 9 * 60 + 55).groupby(day).first()
    post_c = m5["close"].where(hm == 10 * 60 + 55).groupby(day).first()
    df = pd.DataFrame({"o": o, "pc": pre_c, "po": post_o, "qc": post_c}).dropna()
    df = df[df.index.weekday < 5]
    cost = COSTS["USDJPY"].round_trip * 100  # pips (1 pip = 0.01)
    g1 = (df["pc"] - df["o"]) * 100 - cost
    g2 = (df["po"] - df["qc"]) * 100 - cost
    got = df.index.isin(list(gotobi_days(df.index)))
    res = {"trosak_pips": cost}
    for name, s in (("G1", g1), ("G2", g2)):
        row = summary(s[got])
        row["kontrola_ne_gotobi"] = summary(s[~got])
        row["bruto_pips"] = round(float((s[got] + cost).mean()), 3)
        row["bruto_pct"] = round(float((s[got] + cost).mean() / 100 / df["o"][got].mean() * 100), 5)
        row["prolaz"] = bool(
            row["n"] >= 500 and row["mean_pips"] > 0 and row["p"] < 0.025 and row["h1"] > 0 and row["h2"] > 0
            and row["post_pub"] > 0 and row["mean_pips"] > row["kontrola_ne_gotobi"]["mean_pips"]
        )
        res[name] = row
    print(json.dumps(res, indent=1))
    (O / "gotobi211.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
