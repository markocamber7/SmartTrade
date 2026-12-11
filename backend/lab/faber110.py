"""Round 110: Faber 10-month SMA timing on 10 equity indices after publication (2007-11 -> 2026-11).

PYTHONPATH=. python -m lab.faber110 <scratchpad_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.halloween109 import MARKETS
from lab.rsi81 import read

OUT = Path(__file__).resolve().parent / "output" / "faber110"
COST = 0.001
START, END = "2007-11", "2026-11"


def sharpe(x: np.ndarray) -> float:
    return float(x.mean() / x.std(ddof=1) * np.sqrt(12))


def max_dd(x: np.ndarray) -> float:
    eq = np.cumprod(1 + x)
    return float((eq / np.maximum.accumulate(eq) - 1).min())


def ann(x: np.ndarray) -> float:
    return float(np.prod(1 + x) ** (12 / len(x)) - 1)


def market(c: pd.Series) -> pd.DataFrame:
    m = c.resample("ME").last().dropna()
    pos = (m > m.rolling(10).mean()).astype(float).shift(1)
    r = m.pct_change()
    turn = pos.diff().abs().fillna(0)
    df = pd.DataFrame({"bh": r, "pos": pos, "tm": pos * r - turn * COST}).loc[START:END].dropna()
    df.index = df.index.to_period("M")
    return df


def run(scratch: Path) -> dict[str, Any]:
    rng = np.random.default_rng(110)
    per = {k: market(read(scratch / d, k)) for k, d in MARKETS.items()}
    bh = pd.DataFrame({k: v["bh"] for k, v in per.items()}).mean(axis=1).to_numpy()
    tm = pd.DataFrame({k: v["tm"] for k, v in per.items()}).mean(axis=1).to_numpy()
    n = len(bh)
    h = n // 2
    rets = pd.DataFrame({k: v["bh"] for k, v in per.items()}).to_numpy()
    frac = np.array([float(v["pos"].mean()) for v in per.values()])
    ctrl = []
    for _ in range(500):
        p = (rng.random(rets.shape) < frac).astype(float)
        turn = np.abs(np.diff(np.vstack([p[:1], p]), axis=0))
        ctrl.append(sharpe((p * rets - turn * COST).mean(axis=1)) - sharpe(bh))
    better = {k: sharpe(v["tm"].to_numpy()) > sharpe(v["bh"].to_numpy()) for k, v in per.items()}
    res = {
        "round": 110,
        "months": n,
        "sharpe_tm": round(sharpe(tm), 3),
        "sharpe_bh": round(sharpe(bh), 3),
        "dd_tm_pct": round(max_dd(tm) * 100, 1),
        "dd_bh_pct": round(max_dd(bh) * 100, 1),
        "ann_tm_pct": round(ann(tm) * 100, 2),
        "ann_bh_pct": round(ann(bh) * 100, 2),
        "markets_better": int(sum(better.values())),
        "per_market": {
            k: {
                "sharpe_tm": round(sharpe(v["tm"].to_numpy()), 3),
                "sharpe_bh": round(sharpe(v["bh"].to_numpy()), 3),
                "invested_pct": round(float(v["pos"].mean()) * 100, 1),
            }
            for k, v in per.items()
        },
        "ctrl_diff_mean": round(float(np.mean(ctrl)), 3),
        "ctrl_diff_p95": round(float(np.percentile(ctrl, 95)), 3),
        "halves_sharpe_tm": [round(sharpe(tm[:h]), 3), round(sharpe(tm[h:]), 3)],
        "halves_sharpe_bh": [round(sharpe(bh[:h]), 3), round(sharpe(bh[h:]), 3)],
    }
    diff = res["sharpe_tm"] - res["sharpe_bh"]
    res["passed"] = bool(
        diff > 0
        and max_dd(tm) >= 0.6 * max_dd(bh)
        and ann(tm) >= 0.8 * ann(bh)
        and res["markets_better"] >= 7
        and diff > res["ctrl_diff_p95"]
        and all(t >= b - 0.1 for t, b in zip(res["halves_sharpe_tm"], res["halves_sharpe_bh"], strict=True))
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1))
