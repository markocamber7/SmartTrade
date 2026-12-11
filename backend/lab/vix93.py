"""Round 93: Connors "VIX stretch" (index > SMA200, vol index >= x % above SMA10 three days in a row -> long,
exit on first close with RSI(2) > 65). Pre-registered in docs/EXPERIMENTS.md.

PYTHONPATH=. python -m lab.vix93 <fred81_dir> <fred92_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import IDX_COST, IDX_SWAP, control, read, rsi2
from lab.rsi81 import trades as rsi_trades

OUT = Path(__file__).resolve().parent / "output" / "vix93"
ALPHA = 0.025


def trades(c: pd.Series, v: pd.Series, thr: float = 0.05, lag: int = 0) -> pd.DataFrame:
    df = pd.concat({"c": c, "v": v}, axis=1).dropna()
    c, v = df["c"], df["v"]
    px, t = c.to_numpy(), c.index
    s200 = c.rolling(200).mean().to_numpy()
    r = rsi2(c).to_numpy()
    stretch = (v / v.rolling(10).mean() - 1 >= thr).astype(int)
    three = (stretch.rolling(3).sum() == 3).to_numpy()
    out = []
    i, n = 200, len(px)
    while i < n - lag - 1:
        if not (px[i] > s200[i] and three[i]):
            i += 1
            continue
        e = i + lag
        j = e + 1
        while j < n and not r[j] > 65:
            j += 1
        if j >= n:
            break
        nights = (t[j] - t[e]).days
        gross = px[j] / px[e] - 1
        out.append(
            {
                "t_sig": t[i],
                "t_in": t[e],
                "t_out": t[j],
                "side": 1,
                "days": j - e,
                "gross": gross,
                "net": gross - IDX_COST - IDX_SWAP * nights,
            }
        )
        i = j + 1
    return pd.DataFrame(out)


def overlap(tr: pd.DataFrame, other: pd.DataFrame) -> float:
    if not len(tr):
        return 0.0
    hit = 0
    for _, row in tr.iterrows():
        hit += bool(((other.t_in <= row.t_in) & (other.t_out >= row.t_in)).any())
    return hit / len(tr)


def evaluate(name: str, c: pd.Series, v: pd.Series, lo: str, hi: str | None, rng) -> dict[str, Any]:
    c = c[c.index >= pd.Timestamp(lo) - pd.Timedelta(days=420)]
    if hi:
        c = c[c.index < hi]

    def cut(x: pd.DataFrame) -> pd.DataFrame:
        return x[x.t_sig >= lo].reset_index(drop=True) if len(x) else x

    tr = cut(trades(c, v))
    st = stats(tr.net.to_numpy()) if len(tr) else {"n": 0}
    if not st["n"]:
        return {"name": name, "n": 0}
    half = len(tr) // 2
    ctrl = control(c, tr, False, rng)
    lag = cut(trades(c, v, lag=1))
    plateau = {}
    for thr in (0.03, 0.05, 0.07, 0.10):
        x = cut(trades(c, v, thr))
        plateau[thr] = float(x.net.mean()) if len(x) else None
    rs = rsi_trades(c, 10, False)
    rs = rs[rs.t_sig >= lo] if len(rs) else rs
    yrs = tr.groupby(tr.t_sig.dt.year).net.agg(["count", "mean"])
    return {
        "name": name,
        "n": st["n"],
        "mean_net_pct": st["mean_r"] * 100,
        "p": st["p"],
        "win": st["win"],
        "pf": st["pf"],
        "wo_top5_pct": (st["without_top5"] or 0) * 100,
        "gross_mean_pct": float(tr.gross.mean() * 100),
        "halves_pct": [float(tr.net.iloc[:half].mean() * 100), float(tr.net.iloc[half:].mean() * 100)],
        "control_mean_pct": float(ctrl.mean() * 100),
        "control_p95_pct": float(np.percentile(ctrl, 95) * 100),
        "lag1_mean_pct": float(lag.net.mean() * 100) if len(lag) else None,
        "plateau_pct": {str(k): (x * 100 if x is not None else None) for k, x in plateau.items()},
        "avg_days": float(tr.days.mean()),
        "overlap_rsi2": overlap(tr, rs),
        "by_year": {int(y): [int(r["count"]), round(r["mean"] * 100, 3)] for y, r in yrs.iterrows()},
    }


def run(d81: Path, d92: Path) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(93)
    ndx, vxn = read(d81, "NASDAQ100"), read(d81, "VXNCLS")
    spx, vix = read(d81, "SP500"), read(d81, "VIXCLS")
    comp = read(d92, "NASDAQCOM")
    main = evaluate("NDX+VXN 2009+", ndx, vxn, "2009-01-01", None, rng)
    rep = evaluate("SPX+VIX 2016+", spx, vix, "2017-10-01", None, rng)
    info = evaluate("NASDAQCOM+VIX 2009+", comp, vix, "2009-01-01", None, rng)
    pre = evaluate("NDX+VXN 2001-2008", ndx, vxn, "2002-01-01", "2009-01-01", rng)
    suspect = (main.get("pf") or 0) > 2 or main.get("win", 0) > 0.7
    plat = sum(x is not None and x > 0 for x in main["plateau_pct"].values()) if main["n"] else 0
    ok = bool(
        main["n"] >= 60
        and main["mean_net_pct"] > 0
        and main["p"] < ALPHA
        and min(main["halves_pct"]) > 0
        and main["wo_top5_pct"] > 0
        and main["mean_net_pct"] > main["control_p95_pct"]
        and (main["lag1_mean_pct"] or -1) > 0
        and plat >= 3
        and rep.get("mean_net_pct", -1) > 0
    )
    res = {
        "round": 93,
        "main": main,
        "spx": rep,
        "nasdaqcom_info": info,
        "pre_pub": pre,
        "suspect_check": suspect,
        "pass": ok,
        "adds_new": bool(main.get("overlap_rsi2", 1) <= 0.8),
    }
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]), Path(sys.argv[2]))
    print("PASS" if r["pass"] else "FAIL", "suspect" if r["suspect_check"] else "", "adds_new", r["adds_new"])
    for k in ("main", "spx", "nasdaqcom_info", "pre_pub"):
        print(k, json.dumps({a: b for a, b in r[k].items() if a != "by_year"}, default=str))
    print("years", r["main"].get("by_year"))
