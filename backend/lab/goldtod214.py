"""Krug 214: gold intraday cycle (Asia long 23-07 UTC, US short 13-20 UTC), OANDA H1 2007-2026.

PYTHONPATH=. python -m lab.goldtod214
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from lab.fxtod209 import p1, windows

O = Path(__file__).parent / "output"
COST = 0.55
A, MID, B = (pd.Timestamp(x, tz="UTC") for x in ("2007-01-01", "2017-01-01", "2026-12-01"))


def main() -> None:
    h = pd.read_pickle(O / "hunt205" / "XAUUSD_H1.pkl")
    h = h[(h.index >= A - pd.Timedelta(days=1)) & (h.index < B) & (h.index.weekday < 5)]
    rng = np.random.default_rng(214)
    res = {}
    for name, (s, e, d) in {"N1": (23, 7, 1), "N2": (13, 20, -1)}.items():
        w = windows(h, s, e)
        w = w[(w.index >= A) & (w.index < B) & (w.index.weekday < 5)]
        raw = w["close"] / w["open"] - 1
        gross = d * raw
        net = gross - COST / w["open"]
        r = net.to_numpy()
        ctrl = [float((np.where(rng.random(len(raw)) < 0.5, 1, -1) * raw - COST / w["open"]).mean())
                for _ in range(1000)]
        yrs = gross.groupby(gross.index.year).mean()
        row = {
            "n": len(r), "mean_pct": round(float(r.mean() * 100), 5), "p": round(p1(r), 6),
            "bruto_pct": round(float(gross.mean() * 100), 5),
            "h1_pct": round(float(net[net.index < MID].mean() * 100), 5),
            "h2_pct": round(float(net[net.index >= MID].mean() * 100), 5),
            "godine_bruto_pozitivno": f"{int((yrs > 0).sum())}/{len(yrs)}",
            "po_godini_bruto_pct": {int(k): round(float(v * 100), 4) for k, v in yrs.items()},
            "ctrl_p95_pct": round(float(np.percentile(ctrl, 95) * 100), 5),
            "god_pct_1x": round(float(r.sum() / ((B - A).days / 365.25) * 100), 2),
        }
        row["prolaz"] = bool(
            row["n"] >= 1000 and row["mean_pct"] > 0 and row["p"] < 0.025 and row["h1_pct"] > 0 and row["h2_pct"] > 0
            and int((yrs > 0).sum()) >= 15 and row["mean_pct"] > row["ctrl_p95_pct"]
        )
        res[name] = row
        print(name, json.dumps(row), flush=True)
    (O / "goldtod214.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
