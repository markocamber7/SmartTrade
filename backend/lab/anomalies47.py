"""Round 47: published anomalies, exact rules, post-publication data only (pre-registered in docs/EXPERIMENTS.md).

PYTHONPATH=. python -m lab.anomalies47
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean

OUT = Path(__file__).resolve().parent / "output" / "anomalies47"
NY, LON = "America/New_York", "Europe/London"
YEARS = [2022, 2023, 2024, 2025]
IDX = {"US500": ("SPXUSD", "US500"), "NAS100": ("NSXUSD", "US100")}
FX = {"EURUSD": "EURUSD", "GBPUSD": "GBPUSD"}
SWAP_IDX = 0.0002  # per night, fraction of notional (as round 45)
CRYPTO_COST = 0.0018
K = 8
ALPHA = 0.05 / K
PAPERS = {
    "H1": "Gao, Han, Li, Zhou (JFE 2018): prvih pola sata predviđa zadnjih pola sata",
    "H2": "Shen, Urquhart, Wang (Financial Review 2022): Bitcoin intraday momentum",
    "H3": "Kelly i Clark (2011); Lou, Polk, Skouras (JFE 2019): noćni povrat",
    "H4": "Lakonishok i Smidt (1988); McConnell i Xu (2008): prijelaz mjeseca",
    "H5": "Melvin i Prins (JIMF 2015): rebalans na kraju mjeseca uz London fix",
}


def at(m1: pd.DataFrame, local: pd.Series | pd.DatetimeIndex, tol: str = "5min") -> np.ndarray:
    """Close of the last M1 bar at or before each timestamp (NaN when none within `tol`)."""
    ts = pd.DatetimeIndex(local).tz_convert("UTC")
    i = m1.index.searchsorted(ts, side="right") - 1
    out = np.full(len(ts), np.nan)
    ok = i >= 0
    px = m1["close"].to_numpy()
    out[ok] = px[i[ok]]
    gap = np.full(len(ts), np.inf)
    gap[ok] = (ts[ok] - m1.index[i[ok]]).total_seconds()
    out[gap > pd.Timedelta(tol).total_seconds()] = np.nan
    return out


def days(m1: pd.DataFrame, tz: str) -> pd.DatetimeIndex:
    """Local trading days (Mon–Fri) that have data at 10:00 local."""
    d = pd.DatetimeIndex(sorted(set(m1.index.tz_convert(tz).normalize())))
    return d[d.dayofweek < 5]


def stamp(d: pd.DatetimeIndex, hhmm: str) -> pd.DatetimeIndex:
    h, m = map(int, hhmm.split(":"))
    return pd.DatetimeIndex([x + pd.Timedelta(hours=h, minutes=m) for x in d.tz_localize(None)]).tz_localize(
        d.tz, nonexistent="shift_forward", ambiguous=False
    )


def trades_frame(
    day: pd.DatetimeIndex, entry: np.ndarray, exit_: np.ndarray, side: np.ndarray, cost: np.ndarray
) -> pd.DataFrame:
    ok = np.isfinite(entry) & np.isfinite(exit_) & (side != 0)
    gross = side * (exit_ - entry) / entry
    return pd.DataFrame({"day": day[ok], "gross": gross[ok], "net": (gross - cost / entry)[ok], "side": side[ok]})


def h1(m1: pd.DataFrame, key: str) -> pd.DataFrame:
    d = days(m1, NY)
    c16 = at(m1, stamp(d, "16:00"))
    prev = np.r_[np.nan, c16[:-1]]
    p10, p1530 = at(m1, stamp(d, "10:00")), at(m1, stamp(d, "15:30"))
    side = np.sign(p10 - prev)
    from engine.costs import COSTS

    return trades_frame(d, p1530, c16, np.nan_to_num(side), np.full(len(d), COSTS[key].round_trip))


def h2(m1: pd.DataFrame) -> pd.DataFrame:
    d = pd.DatetimeIndex(sorted(set(m1.index.normalize())))
    o, p30 = at(m1, d - pd.Timedelta(minutes=1)), at(m1, d + pd.Timedelta(minutes=30))
    side = np.sign(p30 - o)
    e, x = at(m1, d + pd.Timedelta(hours=23, minutes=30)), at(m1, d + pd.Timedelta(hours=23, minutes=59))
    return trades_frame(d, e, x, np.nan_to_num(side), CRYPTO_COST * e)


def h3(m1: pd.DataFrame, key: str) -> pd.DataFrame:
    from engine.costs import COSTS

    d = days(m1, NY)
    e = at(m1, stamp(d, "16:00"))
    nxt = d[1:]
    x = np.r_[at(m1, stamp(nxt, "09:30")), np.nan]
    nights = np.r_[(nxt.tz_localize(None) - d[:-1].tz_localize(None)).days, 1].astype(float)
    nights[nights > 4] = np.nan  # holiday gap / missing data
    cost = COSTS[key].round_trip + SWAP_IDX * e * nights
    x[~np.isfinite(nights)] = np.nan
    return trades_frame(d, e, x, np.ones(len(d)), cost)


def month_edges(d: pd.DatetimeIndex) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    s = pd.Series(d, index=d)
    by = s.groupby([d.year, d.month])
    keys = sorted(by.groups)
    out = []
    for a, b in zip(keys, keys[1:], strict=False):
        cur, nxt = by.get_group(a), by.get_group(b)
        if len(cur) >= 2 and len(nxt) >= 3:
            out.append((cur.iloc[-2], nxt.iloc[2]))
    return out


def h4(m1: pd.DataFrame, key: str) -> pd.DataFrame:
    from engine.costs import COSTS

    d = days(m1, NY)
    pairs = month_edges(d)
    a = pd.DatetimeIndex([p[0] for p in pairs])
    b = pd.DatetimeIndex([p[1] for p in pairs])
    e, x = at(m1, stamp(a, "16:00")), at(m1, stamp(b, "16:00"))
    nights = (b.tz_localize(None) - a.tz_localize(None)).days.to_numpy(float)
    return trades_frame(a, e, x, np.ones(len(a)), COSTS[key].round_trip + SWAP_IDX * e * nights)


def h5(m1: pd.DataFrame, key: str, spx: pd.DataFrame) -> pd.DataFrame:
    from engine.costs import COSTS

    d = days(m1, LON)
    last = pd.DatetimeIndex(pd.Series(d, index=d).groupby([d.year, d.month]).max().to_numpy()).tz_convert(LON)
    first = pd.DatetimeIndex(pd.Series(d, index=d).groupby([d.year, d.month]).min().to_numpy()).tz_convert(LON)
    t10 = stamp(last, "10:00")
    eq_start = at(spx, stamp(first, "00:00"), tol="4D")  # last US500 price before the month started
    eq_now = at(spx, t10, tol="2h")
    side = np.where(eq_now > eq_start, 1.0, np.where(eq_now < eq_start, -1.0, 0.0))  # equities up → sell USD
    e, x = at(m1, t10), at(m1, stamp(last, "16:00"))
    return trades_frame(last, e, x, side, np.full(len(last), COSTS[key].round_trip))


def stats(t: pd.DataFrame) -> dict[str, Any]:
    if t.empty:
        return {"n": 0}
    r = t["net"].to_numpy()
    half = len(r) // 2
    top = np.sort(r)[:-5] if len(r) > 5 else r[:0]
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    years = {str(y): {"n": int(len(g)), "mean_pct": float(g.net.mean() * 100)} for y, g in t.groupby(t["day"].dt.year)}
    ok = (
        len(r) >= 50
        and r.mean() > 0
        and p_value_positive_mean(r) < ALPHA
        and r[:half].mean() > 0
        and r[half:].mean() > 0
        and len(top)
        and top.mean() > 0
    )
    pf = float(pos / neg) if neg > 0 else None
    win = float((r > 0).mean())
    sus = (pf or 0) > 2 or win > 0.7
    return {
        "n": int(len(r)),
        "mean_pct": float(r.mean() * 100),
        "gross_mean_pct": float(t["gross"].mean() * 100),
        "p": float(p_value_positive_mean(r)),
        "win": win,
        "pf": pf,
        "half1_pct": float(r[:half].mean() * 100),
        "half2_pct": float(r[half:].mean() * 100),
        "without_top5_pct": float(top.mean() * 100) if len(top) else None,
        "total_pct": float(r.sum() * 100),
        "years": years,
        "from": str(t["day"].min())[:10],
        "to": str(t["day"].max())[:10],
        "passes": bool(ok and not sus),
        "suspicious": bool(ok and sus),
    }


def run() -> dict[str, Any]:
    from engine.data import load_m1
    from lab.orderflow44 import load_crypto_m1

    idx = {k: load_m1(hd, YEARS)[["close"]] for k, (hd, _) in IDX.items()}
    fx = {k: load_m1(k, YEARS)[["close"]] for k in FX}
    tests: dict[str, pd.DataFrame] = {}
    for k, (_, key) in IDX.items():
        tests[f"H1 {k}"] = h1(idx[k], key)
        tests[f"H3 {k}"] = h3(idx[k], key)
    for s in ("BTCUSDT", "ETHUSDT"):
        tests[f"H2 {s}"] = h2(load_crypto_m1(s)[["close"]])
    tests["H4 US500+NAS100"] = pd.concat([h4(idx[k], key) for k, (_, key) in IDX.items()]).sort_values("day")
    tests["H5 EURUSD+GBPUSD"] = pd.concat([h5(fx[k], k, idx["US500"]) for k in FX]).sort_values("day")
    res = {name: {"paper": PAPERS[name[:2]], **stats(t)} for name, t in tests.items()}
    for name, v in res.items():
        print(
            name,
            {k: (round(x, 4) if isinstance(x, float) else x) for k, x in v.items() if k not in ("years", "paper")},
            flush=True,
        )
    out = {
        "round": 47,
        "alpha": ALPHA,
        "k": K,
        "tests": res,
        "passed": [k for k, v in res.items() if v.get("passes")],
        "no_data": {
            "Pre-FOMC drift": "nema pouzdanih datuma FOMC-a 2022–2024 u repou",
            "USDJPY, US30": "nema podataka",
        },
        "note": "Pravila iz radova bez podešavanja; samo podaci nakon objave. Informativno, nije financijski savjet.",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(out, default=str, indent=1))
    return out


if __name__ == "__main__":
    print("prošlo:", run()["passed"] or "ništa")
