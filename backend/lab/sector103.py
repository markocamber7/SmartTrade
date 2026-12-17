"""Round 103: US industry momentum (Moskowitz & Grinblatt 1999) on FRED Nasdaq US sector indices (pre-registered).

PYTHONPATH=. python -m lab.sector103 <fred103_dir>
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

OUT = Path(__file__).resolve().parent / "output" / "sector103"
CODES = [10, 15, 20, 30, 35, 40, 45, 50, 55, 60, 65]
SIDE = 0.0005
TOP = 3
VARIANTS = {"M6": (6, 0), "M12_1": (12, 1)}


def monthly(d: Path) -> pd.DataFrame:
    px = pd.DataFrame({k: read(d, f"NASDAQNQUSB{k}") for k in CODES}).sort_index()
    return px.groupby(px.index.to_period("M")).last()


def strategy(m: pd.DataFrame, look: int, skip: int, rng: np.random.Generator | None = None) -> pd.DataFrame:
    ret = m.pct_change()
    rows, w_prev = [], pd.Series(0.0, index=m.columns)
    for i in range(look + 1, len(m) - 1):
        past = m.iloc[i - skip] / m.iloc[i - look] - 1
        avail = past.dropna()
        avail = avail[m.iloc[i - look :].notna().all()[avail.index]]
        if len(avail) < 6:
            continue
        pick = list(avail.sort_values().index[-TOP:]) if rng is None else list(rng.choice(avail.index, TOP, False))
        w = pd.Series(0.0, index=m.columns)
        w[pick] = 1 / TOP
        nxt = ret.iloc[i + 1]
        gross = float((w * nxt.fillna(0)).sum())
        turn = float((w - w_prev).abs().sum())
        bench = float(nxt[avail.index].mean())
        rows.append({"t": m.index[i + 1].to_timestamp(), "net": gross - turn * SIDE, "bench": bench})
        drift = w * (1 + nxt.fillna(0))
        w_prev = drift / drift.sum()
    df = pd.DataFrame(rows).set_index("t")
    df["excess"] = df.net - df.bench
    return df


def summarize(df: pd.DataFrame) -> dict[str, Any]:
    ex = df.excess.to_numpy()
    h = len(ex) // 2
    yrs = df.excess.groupby(df.index.year).mean()
    eq = (1 + df.net).cumprod()
    eqb = (1 + df.bench).cumprod()
    return {
        "months": len(ex),
        "mean_excess_pct": float(ex.mean() * 100),
        "p": float(p_value_positive_mean(ex)),
        "sharpe_excess": float(ex.mean() / ex.std(ddof=1) * np.sqrt(12)),
        "halves_pct": [float(ex[:h].mean() * 100), float(ex[h:].mean() * 100)],
        "wo_top5_pct": float(np.sort(ex)[:-5].mean() * 100),
        "years_pos_share": float((yrs > 0).mean()),
        "years_excess_pct": {int(y): round(v * 100, 2) for y, v in yrs.items()},
        "ann_net_pct": float((eq.iloc[-1] ** (12 / len(df)) - 1) * 100),
        "ann_bench_pct": float((eqb.iloc[-1] ** (12 / len(df)) - 1) * 100),
        "max_dd_net_pct": float((eq / eq.cummax() - 1).min() * 100),
        "max_dd_bench_pct": float((eqb / eqb.cummax() - 1).min() * 100),
        "first": str(df.index[0].date()),
    }


def run(d: Path) -> dict[str, Any]:
    m = monthly(d)
    rng = np.random.default_rng(103)
    res: dict[str, Any] = {"round": 103}
    ctrl = np.array([strategy(m, 6, 0, rng).excess.mean() for _ in range(500)]) * 100
    p95 = float(np.percentile(ctrl, 95))
    res["control_mean_pct"], res["control_p95_pct"] = float(ctrl.mean()), p95
    for name, (look, skip) in VARIANTS.items():
        s = summarize(strategy(m, look, skip))
        s["pass"] = bool(
            s["mean_excess_pct"] > 0
            and s["p"] < 0.025
            and s["sharpe_excess"] > 0.3
            and min(s["halves_pct"]) > 0
            and s["wo_top5_pct"] > 0
            and s["years_pos_share"] >= 0.6
            and s["mean_excess_pct"] > p95
        )
        res[name] = s
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1, default=str))
