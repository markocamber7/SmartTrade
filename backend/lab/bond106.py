"""Round 106: time-series momentum on US Treasuries (pre-registered in docs/EXPERIMENTS.md).

PYTHONPATH=. python -m lab.bond106 <fred106_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab.rsi81 import read

OUT = Path(__file__).resolve().parent / "output" / "bond106"
ALPHA = 0.05 / 2
COST = 0.0005
POST = "2010-01-01"
MATURITY = {"DGS2": 2.0, "DGS5": 5.0, "DGS10": 10.0, "DGS30": 30.0}


def par_price(y: float, coupon: float, t: float) -> float:
    """Price per 1 of a semiannual-coupon bond with `t` years left, at annual yield `y` (decimals)."""
    n = t * 2
    r = y / 2
    c = coupon / 2
    if abs(r) < 1e-12:
        return c * n + 1.0
    disc = (1 + r) ** (-n)
    return c * (1 - disc) / r + disc


def monthly_excess(yields: pd.Series, bill: pd.Series, maturity: float) -> pd.Series:
    """Monthly excess total return of a constant-maturity par bond over 3-month bills."""
    y = yields.resample("ME").last().dropna() / 100
    b = bill.resample("ME").last().reindex(y.index).ffill() / 100
    out = {}
    for i in range(1, len(y)):
        y0, y1 = float(y.iloc[i - 1]), float(y.iloc[i])
        ret = par_price(y1, y0, maturity - 1 / 12) - 1 + y0 / 12
        cash = float(b.iloc[i - 1]) / 12 if not np.isnan(b.iloc[i - 1]) else 0.0
        out[y.index[i]] = ret - cash
    return pd.Series(out)


def strategy(ex: pd.Series, long_short: bool) -> pd.DataFrame:
    sig = np.sign(ex.rolling(12).sum())
    if not long_short:
        sig = sig.clip(lower=0)
    pos = sig.shift(1)
    turn = pos.diff().abs().fillna(pos.abs())
    net = pos * ex - turn * COST
    df = pd.DataFrame({"pos": pos, "ex": ex, "net": net}).dropna()
    return df


def evaluate(df: pd.DataFrame, rng: np.random.Generator) -> dict[str, Any]:
    r = df["net"].to_numpy()
    n = len(r)
    h = n // 2
    years = df["net"].groupby(df.index.year).sum()
    top = np.sort(r)[:-5]
    long_frac = float((df["pos"] > 0).mean())
    short_ok = bool((df["pos"] < 0).any())
    ctrl = []
    for _ in range(500):
        u = rng.random(n)
        p = np.where(u < long_frac, 1.0, -1.0 if short_ok else 0.0)
        turn = np.abs(np.diff(np.concatenate([[0.0], p])))
        ctrl.append(float(np.mean(p * df["ex"].to_numpy() - turn * COST)))
    post = df.loc[POST:, "net"]
    eq = (1 + df["net"]).cumprod()
    return {
        "months": n,
        "start": str(df.index[0].date()),
        "mean": float(r.mean()),
        "p": p_value_positive_mean(r),
        "sharpe": float(r.mean() / r.std(ddof=1) * np.sqrt(12)),
        "halves": [float(r[:h].mean()), float(r[h:].mean())],
        "post2010": float(post.mean()),
        "post2010_n": len(post),
        "years_pos": float((years > 0).mean()),
        "without_top5": float(top.mean()),
        "ctrl_mean": float(np.mean(ctrl)),
        "ctrl_p95": float(np.percentile(ctrl, 95)),
        "long_frac": long_frac,
        "ann": float(r.mean() * 12),
        "max_dd": float((eq / eq.cummax() - 1).min()),
        "bh_mean": float(df["ex"].mean()),
    }


def passed(e: dict[str, Any]) -> bool:
    return (
        e["mean"] > 0
        and e["p"] < ALPHA
        and min(e["halves"]) > 0
        and e["post2010"] > 0
        and e["years_pos"] >= 0.55
        and e["without_top5"] > 0
        and e["mean"] > e["ctrl_p95"]
    )


def main(d: Path) -> None:
    rng = np.random.default_rng(106)
    bill = read(d, "DTB3")
    res: dict[str, Any] = {}
    for sid, mat in MATURITY.items():
        ex = monthly_excess(read(d, sid), bill, mat)
        for name, ls in (("T1", True), ("T2", False)):
            res[f"{sid}_{name}"] = evaluate(strategy(ex, ls), rng)
    out: dict[str, Any] = {"results": res, "verdict": {}}
    for v in ("T1", "T2"):
        main_ok = passed(res[f"DGS10_{v}"])
        rep = sum(res[f"{s}_{v}"]["mean"] > 0 for s in ("DGS2", "DGS5", "DGS30"))
        out["verdict"][v] = {"main": main_ok, "replications": rep, "pass": main_ok and rep >= 2}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(out, indent=2))
    for k, e in res.items():
        print(
            f"{k:10s} n{e['months']} {e['start']} mean {e['mean'] * 100:+.3f}% p {e['p']:.4f} "
            f"SR {e['sharpe']:.2f} halves {e['halves'][0] * 100:+.3f}/{e['halves'][1] * 100:+.3f} "
            f"post {e['post2010'] * 100:+.3f} yrs {e['years_pos']:.0%} wo5 {e['without_top5'] * 100:+.3f} "
            f"ctrl {e['ctrl_mean'] * 100:+.3f}/{e['ctrl_p95'] * 100:+.3f} long {e['long_frac']:.0%} "
            f"ann {e['ann']:.1%} dd {e['max_dd']:.1%} bh {e['bh_mean'] * 100:+.3f}"
        )
    print(out["verdict"])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
