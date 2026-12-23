"""Round 112: yield-curve slope timing of Treasury excess returns (pre-registered).

PYTHONPATH=. python -m lab.slope112 <fred106_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.bond106 import COST, MATURITY, monthly_excess
from lab.rsi81 import read

OUT = Path(__file__).resolve().parent / "output" / "slope112"


def welch_p(a: np.ndarray, b: np.ndarray) -> float:
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    t = (a.mean() - b.mean()) / se
    return 0.5 * math.erfc(t / math.sqrt(2))


def frame(d: Path, sid: str) -> pd.DataFrame:
    bill = read(d, "DTB3")
    ex = monthly_excess(read(d, sid), bill, MATURITY[sid])
    slope = (read(d, sid).resample("ME").last() - bill.resample("ME").last()).dropna()
    med = slope.rolling(120).median().shift(1)
    on = (slope > med).astype(float).where(med.notna())
    pos = on.shift(1).reindex(ex.index)
    turn = pos.diff().abs().fillna(0)
    return pd.DataFrame({"ex": ex, "pos": pos, "net": pos * ex - turn * COST}).dropna()


def evaluate(df: pd.DataFrame) -> dict[str, Any]:
    on, off = df.ex[df.pos > 0].to_numpy(), df.ex[df.pos == 0].to_numpy()
    h = len(df) // 2
    halves = []
    for part in (df.iloc[:h], df.iloc[h:]):
        halves.append(float(part.ex[part.pos > 0].mean() - part.ex[part.pos == 0].mean()))
    sr = lambda x: float(x.mean() / x.std(ddof=1) * np.sqrt(12))  # noqa: E731
    return {
        "months": len(df),
        "on_frac": round(float((df.pos > 0).mean()), 3),
        "mean_on_pct": round(float(on.mean()) * 100, 3),
        "mean_off_pct": round(float(off.mean()) * 100, 3),
        "diff_pct": round(float(on.mean() - off.mean()) * 100, 3),
        "p": round(welch_p(on, off), 4),
        "halves_diff_pct": [round(x * 100, 3) for x in halves],
        "mean_net_pct": round(float(df.net.mean()) * 100, 3),
        "sharpe_strategy": round(sr(df.net), 3),
        "sharpe_bh": round(sr(df.ex), 3),
    }


def run(d: Path) -> dict[str, Any]:
    res: dict[str, Any] = {"round": 112}
    for sid in ("DGS10", "DGS5", "DGS30"):
        f = frame(d, sid)
        res[f"{sid}_main"] = evaluate(f.loc["1992-01":"2026-11"])
        res[f"{sid}_pre"] = evaluate(f.loc[:"1991-12"]) if len(f.loc[:"1991-12"]) > 24 else None
    m = res["DGS10_main"]
    res["passed"] = bool(
        m["diff_pct"] > 0
        and m["p"] < 0.05
        and m["sharpe_strategy"] > m["sharpe_bh"]
        and m["mean_net_pct"] > 0
        and min(m["halves_diff_pct"]) > 0
        and res["DGS5_main"]["diff_pct"] > 0
        and res["DGS30_main"]["diff_pct"] > 0
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1))
