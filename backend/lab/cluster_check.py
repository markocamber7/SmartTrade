"""Informativna provjera klastera: p iz MJESEČNOG ZBROJA R (portfelj s jednakim rizikom po tradeu) za sve noćne
prolaze i za kripto_x (krug 155). Otporno na istovremene tradeove na više coinova unutar mjeseca.

PYTHONPATH=. python -m lab.cluster_check <scratchpad>  → lab/output/cluster_check.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg, p_value_positive_mean
from lab import hunt139 as L
from lab import hunt143 as X
from lab.hunt138 import Hunt, trade_list
from lab.night_report import SOURCES, O, sets_for


def monthly_sum_p(tr: list[tuple[pd.Timestamp, float]], a: pd.Timestamp, b: pd.Timestamp) -> dict:
    sr = pd.Series([x for _, x in tr], index=pd.DatetimeIndex([t for t, _ in tr]))
    months = pd.period_range(a.tz_localize(None), (b - pd.Timedelta(days=1)).tz_localize(None), freq="M")
    m = sr.groupby(sr.index.tz_localize(None).to_period("M")).sum().reindex(months, fill_value=0.0).to_numpy()
    return {
        "monthly": [round(float(x), 4) for x in m],
        "months": len(m),
        "mean_month_r": float(m.mean()),
        "p_month_sum": float(p_value_positive_mean(m)),
        "pos_months": float((m > 0).mean()),
    }


def trades(h: Hunt, idea: dict, sigfn) -> list[tuple[pd.Timestamp, float]]:
    out = []
    for df in h.sets.values():
        for t in trade_list(df, idea, h.cost, h.swap, sigfn(df, idea)):
            if h.split[1] <= t["signal_ts"] < h.split[2]:
                out.append((t["signal_ts"], t["net_r"]))
    return out


def main(scratch: str) -> None:
    from lab import hunt155 as K
    from lab.hunt140 import CLASSES as _  # noqa: F401
    from lab.hunt147 import CLASSES as __  # noqa: F401

    sp = Path(scratch)
    res = []
    src = [(rnd, cls, f, gram) for rnd, cls, f, gram in SOURCES] + [
        (155, "kripto_x", O / "hunt155" / "kripto_x.json", "x")
    ]
    for rnd, cls, f, gram in src:
        if not f.exists():
            continue
        wins = [r for r in json.loads(f.read_text()) if r["result"]["verdict"] in ("prošao", "sumnja na grešku")]
        if not wins:
            continue
        h = Hunt(cls, K.data(cls) if gram == "x" else sets_for(cls, sp))
        sigfn = X.signals if gram == "x" else (L.signals if gram == "139" else h.sigfn)
        for r in wins:
            c = monthly_sum_p(trades(h, r["idea"], sigfn), h.split[1], h.split[2])
            res.append({"krug": rnd, "klasa": cls, "id": r["id"], "pravilo": r["text"], **c})
        print(rnd, cls, len(wins), flush=True)
    for cls in sorted({r["klasa"] for r in res}):
        s = [r for r in res if r["klasa"] == cls]
        mask = benjamini_hochberg(np.array([r["p_month_sum"] for r in s]), 0.05)[0]
        for r, m in zip(s, mask, strict=True):
            r["bh_klasa"] = bool(m)
        print(cls, len(s), "p<0.05:", sum(r["p_month_sum"] < 0.05 for r in s), "BH:", int(mask.sum()))
    (O / "cluster_check.json").write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
