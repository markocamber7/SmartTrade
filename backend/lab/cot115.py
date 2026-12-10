"""Round 115: fade small (non-reportable) traders in CFTC COT data on FX, gold and Nasdaq-100 (pre-registered).

Official CFTC Public Reporting API (Socrata), Legacy Futures Only. Cached in lab/output/cot115/*.json.
PYTHONPATH=. python -m lab.cot115 <scratchpad_dir>
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from lab.orb49 import stats
from lab.rsi81 import read
from lab.tsmom73 import FX

OUT = Path(__file__).resolve().parent / "output" / "cot115"
API = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
CODES = {
    "EUR": "099741",
    "GBP": "096742",
    "JPY": "097741",
    "CHF": "092741",
    "CAD": "090741",
    "AUD": "232741",
    "GOLD": "088691",
    "NDX": "209742",
}
COST = {"fx": (0.0002, 0.0001), "GOLD": (0.0018, 0.0), "NDX": (0.0003, 0.0002)}
START, END = pd.Timestamp("2006-01-01"), pd.Timestamp("2026-11-30")
Z = 1.0


def fetch(code: str) -> pd.DataFrame:
    cache = OUT / f"{code}.json"
    if not cache.exists():
        params = {
            "$select": "report_date_as_yyyy_mm_dd,open_interest_all,nonrept_positions_long_all,"
            "nonrept_positions_short_all",
            "$where": f"cftc_contract_market_code='{code}' AND report_date_as_yyyy_mm_dd >= '2002-01-01'",
            "$order": "report_date_as_yyyy_mm_dd",
            "$limit": 5000,
        }
        r = requests.get(API, params=params, timeout=60)
        r.raise_for_status()
        OUT.mkdir(parents=True, exist_ok=True)
        cache.write_text(r.text)
        time.sleep(2)
    df = pd.DataFrame(json.loads(cache.read_text()))
    df.index = pd.to_datetime(df.pop("report_date_as_yyyy_mm_dd"))
    df = df.apply(pd.to_numeric).sort_index()
    df = df[~df.index.duplicated()]
    net = (df["nonrept_positions_long_all"] - df["nonrept_positions_short_all"]) / df["open_interest_all"]
    z = (net - net.rolling(156).mean().shift(1)) / net.rolling(156).std().shift(1)
    return pd.DataFrame({"net": net, "z": z})


def prices(scratch: Path, m: str) -> pd.Series:
    if m in FX:
        sid, inv = FX[m]
        s = read(scratch / "fred73", sid)
        return 1 / s if inv else s
    if m == "NDX":
        return read(scratch / "fred81", "NASDAQ100")
    cache = OUT / "PAXGUSDT_1d.json"
    if not cache.exists():
        rows, start = [], 1567296000000  # 2019-09-01
        while True:
            r = requests.get(
                "https://data-api.binance.vision/api/v3/klines",
                params={"symbol": "PAXGUSDT", "interval": "1d", "startTime": start, "limit": 1000},
                timeout=60,
            )
            r.raise_for_status()
            k = r.json()
            rows += k
            if len(k) < 1000:
                break
            start = k[-1][0] + 1
            time.sleep(1)
        cache.write_text(json.dumps(rows))
    k = json.loads(cache.read_text())
    d = pd.Series([float(x[4]) for x in k], index=pd.to_datetime([x[0] for x in k], unit="ms"))
    return d.loc["2019-10-01":"2026-11-30"]


def trades(cot: pd.DataFrame, px: pd.Series, m: str) -> pd.DataFrame:
    cost, swap = COST["fx"] if m in FX else COST[m]
    out = []
    dates = px.index
    for t, row in cot.iterrows():
        if np.isnan(row.z) or abs(row.z) <= Z:
            continue
        release = t + pd.Timedelta(days=3)  # Tuesday report -> Friday release
        if release < dates[0]:
            continue
        i = dates.searchsorted(release + pd.Timedelta(days=1))  # first trading day after the release Friday
        if i >= len(dates):
            continue
        e = dates[i]
        j = dates.searchsorted(e + pd.Timedelta(days=7))
        if j >= len(dates) or e < START or e > END:
            continue
        x = dates[j]
        side = -1.0 if row.z > Z else 1.0
        g = float(px.iloc[j] / px.iloc[i] - 1)
        nights = (x - e).days
        out.append(
            {
                "t": e,
                "m": m,
                "side": side,
                "ret": g,
                "net": side * g - cost - swap * nights,
                "cost": cost + swap * nights,
            }
        )
    return pd.DataFrame(out)


def run(scratch: Path) -> dict[str, Any]:
    allt = pd.concat([trades(fetch(c), prices(scratch, m), m) for m, c in CODES.items()])
    allt = allt.sort_values("t").reset_index(drop=True)
    st = stats(allt.net.to_numpy())
    h = len(allt) // 2
    rng = np.random.default_rng(115)
    ret, cost = allt.ret.to_numpy(), allt.cost.to_numpy()
    ctrl = np.array([np.mean(rng.choice([-1.0, 1.0], len(ret)) * ret - cost) for _ in range(1000)])
    per = allt.groupby("m").net.agg(["mean", "count"])
    yrs = allt.groupby(allt.t.dt.year).net.mean()
    follow = (-allt.side * allt.ret - allt.cost).mean()
    res = {
        "round": 115,
        **st,
        "halves": [float(allt.net.iloc[:h].mean()), float(allt.net.iloc[h:].mean())],
        "per_market": {
            k: {"mean_pct": round(float(v["mean"]) * 100, 3), "n": int(v["count"])} for k, v in per.iterrows()
        },
        "markets_pos": int((per["mean"] > 0).sum()),
        "years_pos": float((yrs > 0).mean()),
        "years_pct": {int(k): round(float(v) * 100, 3) for k, v in yrs.items()},
        "control_mean": float(ctrl.mean()),
        "control_p95": float(np.percentile(ctrl, 95)),
        "follow_small_traders_mean": float(follow),
    }
    res["passed"] = bool(
        st["n"] >= 300
        and st["mean_r"] > 0
        and st["p"] < 0.05
        and min(res["halves"]) > 0
        and res["markets_pos"] >= 5
        and (st["without_top5"] or -1) > 0
        and res["years_pos"] >= 0.6
        and st["mean_r"] > res["control_p95"]
    )
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1, default=str))
