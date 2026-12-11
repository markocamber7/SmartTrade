"""Round 91: turn of month and pre-holiday on NASDAQ-100 1986-2026, post-publication (pre-registered).

PYTHONPATH=. python -m lab.cal91 <fred81_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.orb49 import stats
from lab.rsi81 import IDX_COST, IDX_SWAP, read

OUT = Path(__file__).resolve().parent / "output" / "cal91"
POST = "2009-01-01"
ALPHA = 0.05 / 2


def tom_pairs(t: pd.DatetimeIndex) -> list[tuple[int, int]]:
    """(entry idx = close of day -2, exit idx = close of trading day +3 of the next month)."""
    ym = t.year * 12 + t.month
    starts = np.where(np.diff(ym) != 0)[0] + 1  # first trading day of each new month
    out = []
    for s in starts:
        e, x = s - 2, s + 2
        if e >= 0 and x < len(t):
            out.append((e, x))
    return out


def preholiday_pairs(t: pd.DatetimeIndex) -> list[tuple[int, int]]:
    """Pre-holiday day = trading day followed by a weekday without trading. Entry close before it, exit its close."""
    out = []
    for i in range(1, len(t) - 1):
        nxt = t[i] + pd.Timedelta(days=1)
        while nxt.dayofweek >= 5:
            nxt += pd.Timedelta(days=1)
        if nxt < t[i + 1]:
            out.append((i - 1, i))
    return out


def trades(c: pd.Series, pairs: list[tuple[int, int]]) -> pd.DataFrame:
    px, t = c.to_numpy(), c.index
    rows = []
    for e, x in pairs:
        gross = px[x] / px[e] - 1
        nights = (t[x] - t[e]).days
        rows.append(
            {"t_in": t[e], "t_out": t[x], "days": x - e, "gross": gross, "net": gross - IDX_COST - IDX_SWAP * nights}
        )
    return pd.DataFrame(rows)


def control(c: pd.Series, tr: pd.DataFrame, rng, n_perm: int = 1000) -> np.ndarray:
    px, t = c.to_numpy(), c.index
    lo, hi = np.searchsorted(t, tr.t_in.min()), np.searchsorted(t, tr.t_out.max())
    hold = tr.days.to_numpy()
    out = np.empty(n_perm)
    for k in range(n_perm):
        e = rng.integers(lo, hi - hold, size=len(hold))
        x = e + hold
        nights = (t[x] - t[e]).days.to_numpy()
        out[k] = np.mean(px[x] / px[e] - 1 - IDX_COST - IDX_SWAP * nights)
    return out


def evaluate(name: str, c: pd.Series, fn, lo: str, hi: str | None, rng) -> dict[str, Any]:
    tr = trades(c, fn(c.index))
    tr = tr[tr.t_in >= lo]
    if hi:
        tr = tr[tr.t_in < hi]
    tr = tr.reset_index(drop=True)
    st = stats(tr.net.to_numpy())
    half = len(tr) // 2
    ctrl = control(c, tr, rng)
    yrs = tr.groupby(tr.t_in.dt.year).net.agg(["count", "mean"])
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
        "avg_days": float(tr.days.mean()),
        "by_year": {int(y): [int(r["count"]), round(r["mean"] * 100, 3)] for y, r in yrs.iterrows()},
    }


def run(d81: Path) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(91)
    ndx, spx, dji = read(d81, "NASDAQ100"), read(d81, "SP500"), read(d81, "DJIA")
    res: dict[str, Any] = {"round": 91}
    for key, fn in (("T", tom_pairs), ("H", preholiday_pairs)):
        main = evaluate(f"{key} NDX 2009+", ndx, fn, POST, None, rng)
        pre = evaluate(f"{key} NDX 1986-2008", ndx, fn, "1986-01-01", POST, rng)
        rep = evaluate(f"{key} SPX 2016+", spx, fn, "2017-01-01", None, rng)
        dj = evaluate(f"{key} DJIA 2016+", dji, fn, "2017-01-01", None, rng)
        suspect = (main["pf"] or 0) > 2 or main["win"] > 0.7
        ok = bool(
            main["n"] >= 100
            and main["mean_net_pct"] > 0
            and main["p"] < ALPHA
            and min(main["halves_pct"]) > 0
            and main["wo_top5_pct"] > 0
            and main["mean_net_pct"] > main["control_p95_pct"]
            and rep["mean_net_pct"] > 0
        )
        res[key] = {"main": main, "pre_pub": pre, "spx": rep, "djia_info": dj, "suspect_check": suspect, "pass": ok}
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]))
    for k in ("T", "H"):
        print(k, "PASS" if r[k]["pass"] else "FAIL", "suspect" if r[k]["suspect_check"] else "")
        for part in ("main", "pre_pub", "spx", "djia_info"):
            m = {a: b for a, b in r[k][part].items() if a != "by_year"}
            print("  ", part, json.dumps(m, default=lambda v: round(v, 4) if isinstance(v, float) else str(v)))
        print("   years", r[k]["main"]["by_year"])
