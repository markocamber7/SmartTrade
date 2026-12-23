"""Round 80: central-bank policy direction bias on FX (+ pullback / + trend), monthly, FRED data.

Pre-registered in docs/EXPERIMENTS.md. PYTHONPATH=. python -m lab.kosanovic80 <fred_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.tsmom73 import ALPHA, FX, TEST, TRAIN_END, load, monthly_panel, portfolio, summary

OUT = Path(__file__).resolve().parent / "output" / "kosanovic80"


def rules(panel: dict[str, pd.DataFrame], rates: pd.DataFrame) -> dict[str, dict[str, pd.Series]]:
    rm = rates.copy()
    rm.index = rm.index.to_period("M")
    rm = rm.shift(1)  # rate of month m-1 known at the end of month m
    out: dict[str, dict[str, pd.Series]] = {"K1_policy": {}, "K2_policy_pullback": {}, "K3_policy_trend": {}}
    for a in FX:
        if a not in rm:
            continue
        f = panel[a]
        k1 = np.sign((rm[a] - rm[a].shift(6)) - (rm["USD"] - rm["USD"].shift(6))).reindex(f.index)
        out["K1_policy"][a] = k1
        out["K2_policy_pullback"][a] = k1.where(f["s21"] == -k1, 0.0)
        out["K3_policy_trend"][a] = k1.where(f["s63"] == k1, 0.0)
    return out


def run(d: Path) -> dict[str, Any]:
    px, rates = load(d)
    panel = {a: p for a, p in monthly_panel(px).items() if a in FX}
    rng = np.random.default_rng(80)
    res: dict[str, Any] = {"round": 80, "alpha": ALPHA, "rules": {}}

    def window(s: pd.Series, lo: str | None, hi: str) -> pd.Series:
        t = s.index.to_timestamp()
        return s[((t >= lo) if lo else True) & (t <= hi)]

    for name, sig in rules(panel, rates).items():
        pr = portfolio(panel, sig)
        tr, te = window(pr, None, TRAIN_END), window(pr, TEST[0], TEST[1])
        perm = []
        for _ in range(100):
            rs = {
                a: pd.Series(rng.choice([-1.0, 1.0], len(s)), index=s.index).where(s.notna() & (s != 0), 0.0)
                for a, s in sig.items()
            }
            pt = window(portfolio(panel, rs), TEST[0], TEST[1])
            perm.append(float(pt.mean() / pt.std(ddof=1) * math.sqrt(12)))
        st_tr, st_te = summary(tr), summary(te)
        p95 = float(np.percentile(perm, 95))
        expo = float(np.mean([(s.loc[TEST[0][:7] : TEST[1][:7]] != 0).mean() for s in sig.values()]))
        res["rules"][name] = {
            "train": st_tr,
            "test": st_te,
            "perm_sharpe_p95": p95,
            "test_exposure": expo,
            "passes": bool(
                st_te.get("mean_monthly", -1) > 0
                and st_te["p_one_sided"] < ALPHA
                and st_te["sharpe"] > 0.3
                and st_tr.get("mean_monthly", -1) > 0
                and st_te["years_pos"] >= 7
                and st_te["without_top5_mean"] > 0
                and st_te["sharpe"] > p95
            ),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(res, indent=2, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]))
    for k, v in r["rules"].items():
        print(k, "PASS" if v["passes"] else "fail", "exposure", round(v["test_exposure"], 2))
        for part in ("train", "test"):
            s = v[part]
            print(
                f"  {part}: n {s['n_months']} ann {s['ann_return']:.3f} sharpe {s['sharpe']:.2f} "
                f"p {s['p_one_sided']:.4f} yrs {s['years_pos']}/{s['years']} wo5 {s['without_top5_mean']:.4f}"
            )
        print("  perm p95", round(v["perm_sharpe_p95"], 2), "test years", v["test"]["by_year"])
