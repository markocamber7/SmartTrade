"""Round 109: Halloween / Sell-in-May effect after publication (2002-11 -> 2026-10), pre-registered.

PYTHONPATH=. python -m lab.halloween109 <scratchpad_dir>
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

OUT = Path(__file__).resolve().parent / "output" / "halloween109"
MARKETS = {"NASDAQ100": "fred81", "NIKKEI225": "fred92"} | {
    f"NASDAQNQ{c}LC": "fred100" for c in ("DE", "GB", "FR", "HK", "AU", "CA", "CH", "KR")
}
YEARS = range(2002, 2026)  # cycle g: end Oct g -> end Apr g+1 (winter), end Apr g+1 -> end Oct g+1 (summer)


def cycles(c: pd.Series) -> pd.DataFrame:
    m = c.resample("ME").last()
    rows = {}
    for g in YEARS:
        try:
            o0 = m.loc[f"{g}-10"].iloc[0]
            a1 = m.loc[f"{g + 1}-04"].iloc[0]
            o1 = m.loc[f"{g + 1}-10"].iloc[0]
        except (KeyError, IndexError):
            continue
        rows[g] = {"winter": a1 / o0 - 1, "summer": o1 / a1 - 1}
    return pd.DataFrame(rows).T


def run(scratch: Path) -> dict[str, Any]:
    per = {k: cycles(read(scratch / d, k)) for k, d in MARKETS.items()}
    diff = pd.DataFrame({k: v["winter"] - v["summer"] for k, v in per.items()})
    win = pd.DataFrame({k: v["winter"] for k, v in per.items()}).mean(axis=1)
    summ = pd.DataFrame({k: v["summer"] for k, v in per.items()}).mean(axis=1)
    d = diff.mean(axis=1).to_numpy()
    half = len(d) // 2
    # semiannual series: buy & hold = winter, summer alternating; strategy = winter, 0
    bh = np.column_stack([win.to_numpy(), summ.to_numpy()]).ravel()
    st = np.column_stack([win.to_numpy(), np.zeros(len(win))]).ravel()
    sr = lambda x: float(x.mean() / x.std(ddof=1) * np.sqrt(2))  # noqa: E731
    top3 = np.sort(d)[:-3]
    res = {
        "round": 109,
        "years": len(d),
        "mean_diff_pct": round(float(d.mean()) * 100, 2),
        "p": round(p_value_positive_mean(d), 4),
        "pos_years_pct": round(float((d > 0).mean()) * 100, 1),
        "halves_pct": [round(float(d[:half].mean()) * 100, 2), round(float(d[half:].mean()) * 100, 2)],
        "without_top3_pct": round(float(top3.mean()) * 100, 2),
        "markets_pos": int((diff.mean() > 0).sum()),
        "per_market_pct": {k: round(float(v) * 100, 2) for k, v in diff.mean().items()},
        "winter_mean_pct": round(float(win.mean()) * 100, 2),
        "summer_mean_pct": round(float(summ.mean()) * 100, 2),
        "sharpe_winter_only": round(sr(st), 3),
        "sharpe_buy_hold": round(sr(bh), 3),
        "by_year_pct": {int(k): round(float(v) * 100, 2) for k, v in diff.mean(axis=1).items()},
    }
    res["passed"] = bool(
        d.mean() > 0
        and res["p"] < 0.05
        and (d > 0).mean() >= 0.6
        and min(res["halves_pct"]) > 0
        and top3.mean() > 0
        and res["markets_pos"] >= 8
        and res["sharpe_winter_only"] >= res["sharpe_buy_hold"]
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=1))
