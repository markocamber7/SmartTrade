"""Round 57 (informative only): rounds 52-54 again with ZERO costs, to see whether any signal exists before costs.

Zero-cost results can never pass: real trading always pays spread, commission and slippage.

    PYTHONPATH=. python -m lab.nocost57            # D-phase (rounds 53/54)
    python -m lab.nocost57 freqtrade               # 20 freqtrade rules (round 52, needs TA-Lib)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from engine.costs import ZERO_COST
from engine.data import load_m1

OUT = Path(__file__).resolve().parent / "output" / "nocost57"
MARKETS = ["XAUUSD", "EURUSD", "GBPUSD", "US500", "US100"]


def dphase() -> dict[str, Any]:
    from lab import dphase53 as D

    for s in MARKETS:
        D.COSTS[s] = ZERO_COST  # in-process only
    rep: dict[str, Any] = {}
    for s in MARKETS:
        m1, day, week = D.prepare(load_m1(s))
        for name, need in D.VARIANTS.items():
            res = D.evaluate(D.run_variant(m1, day, week, need, sym=s))
            rep[f"{s}/{name}"] = {k: res.get(k) for k in ("n", "mean_r", "win", "pf", "p", "h1", "h2")}
            print(s, name, json.dumps(rep[f"{s}/{name}"]), flush=True)
    return rep


def freqtrade() -> dict[str, Any]:
    from lab import freqtrade52 as FT

    FT.SIDE_COST = 0.0
    FT.OUT = OUT / "freqtrade"
    r = FT.run()
    return {
        k: {x: v.get(x) for x in ("n", "mean_pct", "win", "pf", "h1_pct", "h2_pct")} for k, v in r["strategies"].items()
    }


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "dphase"
    res = freqtrade() if which == "freqtrade" else dphase()
    (OUT / f"{which}.json").write_text(json.dumps(res, indent=2, default=str))
