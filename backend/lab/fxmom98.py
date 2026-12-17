"""Round 98: cross-sectional currency momentum (Menkhoff et al. 2012), post-publication test. Pre-registered.

PYTHONPATH=. python -m lab.fxmom98 <fred73_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from lab.tsmom73 import FX, load, summary

OUT = Path(__file__).resolve().parent / "output" / "fxmom98"
LOOKS = [1, 3, 6, 12]
ALPHA = 0.05 / 4
TC, MARKUP = 0.0002, 0.005
TRAIN = ("1976-01-01", "2012-12-31")
TEST = ("2013-01-01", "2026-10-31")
N_SIDE = 3


def monthly_excess(d: Path) -> pd.DataFrame:
    """Per currency: monthly total return vs USD (spot change + rate differential / 12), indexed by month."""
    px, rates = load(d)
    rates = rates.resample("MS").last().ffill() / 100
    out = {}
    for a in FX:
        p = px[a]
        me = p.groupby(p.index.to_period("M")).last()
        spot = me.pct_change()
        r = rates.set_axis(rates.index.to_period("M"))
        diff = (r[a] - r["USD"]).reindex(spot.index).ffill().shift(1)  # rate known at the start of the month
        out[a] = spot + diff / 12
    return pd.DataFrame(out)


def strategy(x: pd.DataFrame, look: int, rng: np.random.Generator | None = None) -> pd.Series:
    form = (1 + x).rolling(look).apply(np.prod, raw=True) - 1
    rets, w_prev = {}, pd.Series(0.0, index=x.columns)
    for i in range(look, len(x) - 1):
        f = form.iloc[i].dropna()
        nxt = x.iloc[i + 1]
        if len(f) < 2 * N_SIDE:
            continue
        if rng is None:
            order = f.sort_values().index
        else:
            order = pd.Index(rng.permutation(f.index.to_numpy()))
        w = pd.Series(0.0, index=x.columns)
        w[order[-N_SIDE:]] = 1 / N_SIDE
        w[order[:N_SIDE]] = -1 / N_SIDE
        turn = float((w - w_prev).abs().sum())
        gross = float((w * nxt).sum())
        rets[x.index[i + 1]] = gross - turn * TC - MARKUP / 12 * 2
        w_prev = w
    s = pd.Series(rets)
    s.index = s.index.to_timestamp()
    return s


def run(d: Path) -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    x = monthly_excess(d)
    rng = np.random.default_rng(98)
    res: dict[str, Any] = {"round": 98, "by_L": {}}
    for look in LOOKS:
        s = strategy(x, look)
        tr, te = summary(s[TRAIN[0] : TRAIN[1]]), summary(s[TEST[0] : TEST[1]])
        ctrl = [summary(strategy(x, look, rng)[TEST[0] : TEST[1]])["sharpe"] for _ in range(200)]
        p95 = float(np.percentile(ctrl, 95))
        ok = bool(
            te["mean_monthly"] > 0
            and te["p_one_sided"] < ALPHA
            and te["sharpe"] > 0.3
            and tr["mean_monthly"] > 0
            and te["years_pos"] >= 7
            and te["without_top5_mean"] > 0
            and te["sharpe"] > p95
        )
        res["by_L"][look] = {"train": tr, "test": te, "control_p95_sharpe": p95, "pass": ok}
    (OUT / "report.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    r = run(Path(sys.argv[1]))
    for k, v in r["by_L"].items():
        t, e = v["train"], v["test"]
        print(
            k,
            "PASS" if v["pass"] else "FAIL",
            f"train ann {t['ann_return']:.3f} sh {t['sharpe']:.2f} p {t['p_one_sided']:.4f} |",
            f"test ann {e['ann_return']:.3f} sh {e['sharpe']:.2f} p {e['p_one_sided']:.3f}",
            f"yrs {e['years_pos']}/{e['years']}",
            f"wo5 {e['without_top5_mean']:.4f} dd {e['max_dd']:.3f} ctrl95 {v['control_p95_sharpe']:.2f}",
        )
