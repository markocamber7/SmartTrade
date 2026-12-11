"""Krug 210: Donchian A-H4 / A-D1 (round 35 code, unchanged) on 5 other FX majors, OANDA 2005-2026.

PYTHONPATH=. python -m lab.donch210
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pandas as pd

from engine.costs import COSTS, CostModel
from engine.data import resample
from lab.donch207 import stats
from lab.spec5 import common as C
from lab.spec5 import donchian

O = Path(__file__).parent / "output"
PAIRS = ["USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]
EXTRA = {
    "AUDUSD": CostModel(spread=1.4e-4, slippage=0.4e-4, pip=1e-4),
    "USDCAD": CostModel(spread=1.8e-4, slippage=0.4e-4, pip=1e-4),
    "USDCHF": CostModel(spread=1.8e-4, slippage=0.4e-4, pip=1e-4),
    "NZDUSD": CostModel(spread=1.8e-4, slippage=0.4e-4, pip=1e-4),
}
A, MID, B = (int(pd.Timestamp(x, tz="UTC").timestamp()) for x in ("2005-01-01", "2016-01-01", "2026-12-01"))


def main() -> None:
    for k, v in EXTRA.items():
        COSTS.setdefault(k, v)
    cfg = C.load_config()
    p = cfg["donchian"]
    cfg2 = copy.deepcopy(cfg)
    cfg2["common"]["cost_multiplier"] = 2.0
    import lab.donch207 as D7

    D7.MID = MID
    res = {}
    for tf in ("H4", "D"):
        tr1, tr2 = [], []
        for pair in PAIRS:
            h1 = pd.read_pickle(O / "hunt205" / f"{pair}_H1.pkl")
            frame = donchian.calculate_indicators(resample(h1, tf).dropna(subset=["open", "close"]), p, cfg, pair)
            for c, out in ((cfg, tr1), (cfg2, tr2)):
                t = C.run_engine(frame, donchian, pair, p, c)["trades"]
                out += [x for x in t if A <= x["signal_time"] < B and x["exit_reason"] != "kraj podataka"]
        row = {"svi": stats(tr1), "x2": stats(tr2), "bruto": stats(tr1, "gross_r"),
               "po_paru": {q: stats([t for t in tr1 if t["instrument"] == q]) for q in PAIRS}}
        s = row["svi"]
        row["prolaz"] = bool(
            s["n"] >= 30 and s["mean_r"] > 0 and s["p"] < 0.025 and row["x2"]["mean_r"] > 0 and (s["h1"] or 0) > 0
            and (s["h2"] or 0) > 0 and sum((v.get("mean_r") or 0) > 0 for v in row["po_paru"].values()) >= 3
        )
        res[f"A-{tf}"] = row
        print(tf, json.dumps(row), flush=True)
    (O / "donch210.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
