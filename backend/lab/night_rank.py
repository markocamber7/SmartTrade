"""Rang-lista noćnih prolaza (opisno, nakon testa — ne mijenja presude): test razdoblje s običnim i dvostrukim
troškom, najveći pad u R, zadnjih 12 mjeseci, učestalost.

PYTHONPATH=. python -m lab.night_rank <scratchpad>  → lab/output/night_rank.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import p_value_positive_mean
from lab import hunt139 as L
from lab.hunt138 import Hunt, trade_list
from lab.night_report import SOURCES, O, sets_for

LAST12 = pd.Timestamp("2025-12-01", tz="UTC")


def test_trades(h: Hunt, idea: dict, cost: float, swap: float) -> list[tuple[pd.Timestamp, float]]:
    out = []
    for df in h.sets.values():
        sig = h.sigfn(df, idea)
        for t in trade_list(df, idea, cost, swap, sig):
            if h.split[1] <= t["signal_ts"] < h.split[2]:
                out.append((t["signal_ts"], t["net_r"]))
    return sorted(out)


def describe_r(tr: list[tuple[pd.Timestamp, float]], months: float) -> dict:
    r = np.array([x for _, x in tr])
    if not len(r):
        return {"n": 0}
    eq = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.r_[0.0, eq])[1:] - eq))
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    last = [x for ts, x in tr if ts >= LAST12]
    sr = pd.Series(r, index=pd.DatetimeIndex([ts for ts, _ in tr]))
    by_day = sr.groupby(level=0).mean().to_numpy()
    by_month = sr.groupby(sr.index.tz_localize(None).to_period("M")).mean().to_numpy()
    years: dict[str, list[float]] = {}
    for ts, x in tr:
        years.setdefault(str(ts.year), []).append(x)
    return {
        "years": {y: {"n": len(v), "mean_r": float(np.mean(v))} for y, v in sorted(years.items())},
        "signal_days": int(len(by_day)),
        "p_day": float(p_value_positive_mean(by_day)) if len(by_day) > 2 else None,
        "p_month": float(p_value_positive_mean(by_month)) if len(by_month) > 2 else None,
        "n": int(len(r)),
        "mean_r": float(r.mean()),
        "sum_r": float(r.sum()),
        "win": float((r > 0).mean()),
        "pf": float(pos / neg) if neg > 0 else None,
        "max_dd_r": dd,
        "per_month": float(len(r) / months),
        "last12_n": len(last),
        "last12_mean_r": float(np.mean(last)) if last else None,
    }


def main(scratch: str) -> None:
    sp = Path(scratch)
    from lab.hunt140 import CLASSES as _  # noqa: F401
    from lab.hunt142 import CLASSES as __  # noqa: F401
    from lab.hunt147 import CLASSES as ___  # noqa: F401

    out = []
    for rnd, cls, f, gram in SOURCES:
        if not f.exists():
            continue
        wins = [r for r in json.loads(f.read_text()) if r["result"]["verdict"] in ("prošao", "sumnja na grešku")]
        if not wins:
            continue
        h = Hunt(cls, sets_for(cls, sp))
        if gram == "139":
            h.sigfn, h.nbfn = L.signals, L.neighbours
        months = (h.split[2] - h.split[1]).days / 30.44
        for r in wins:
            base = describe_r(test_trades(h, r["idea"], h.cost, h.swap), months)
            dbl = describe_r(test_trades(h, r["idea"], 2 * h.cost, 2 * h.swap), months)
            row = {
                "krug": rnd,
                "klasa": cls,
                "id": r["id"],
                "pravilo": r["text"],
                "presuda": r["result"]["verdict"],
                "p_test": r["result"]["test"]["p"],
                "test": base,
                "dvostruki_trosak_mean_r": dbl.get("mean_r"),
            }
            out.append(row)
            print(
                rnd,
                cls,
                r["id"],
                round(base["mean_r"], 3),
                round(dbl["mean_r"], 3),
                round(base["max_dd_r"], 1),
                base["last12_mean_r"],
                flush=True,
            )
    (O / "night_rank.json").write_text(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main(sys.argv[1])
