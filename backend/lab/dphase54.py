"""Round 54: rule V2 of round 53 unchanged on EURUSD, GBPUSD, US500, US100, without and with SMT (pre-registered).

PYTHONPATH=. python -m lab.dphase54
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from engine.data import load_m1
from lab import dphase53 as D

OUT = Path(__file__).resolve().parent / "output" / "dphase54"
PAIRS = {"EURUSD": "GBPUSD", "GBPUSD": "EURUSD", "US500": "US100", "US100": "US500"}
NEED = D.VARIANTS["V2_dnevni_kvartal"]
ALPHA = 0.05 / 2


def run() -> dict[str, Any]:
    OUT.mkdir(parents=True, exist_ok=True)
    D.ALPHA = ALPHA  # evaluate() uses the module alpha
    prep = {s: D.prepare(load_m1(s)) for s in PAIRS}
    rep: dict[str, Any] = {"round": 54, "alpha": ALPHA, "variants": {}}
    for name, smt in (("54A_bez_SMT", False), ("54B_SMT", True)):
        pooled: list[dict[str, Any]] = []
        ctrl: list[dict[str, Any]] = []
        per: dict[str, Any] = {}
        for sym, par in PAIRS.items():
            m1, day, week = prep[sym]
            partner = prep[par][0] if smt else None
            rows = D.run_variant(m1, day, week, NEED, sym=sym, partner=partner)
            crow = D.run_variant(m1, day, week, NEED, control=True, sym=sym, partner=partner)
            for r in rows + crow:
                r["sym"] = sym
            pooled += rows
            ctrl += crow
            e = D.evaluate(rows)
            per[sym] = {k: e.get(k) for k in ("n", "mean_r", "win", "p", "h1", "h2")}
        res = D.evaluate(sorted(pooled, key=lambda r: pd.Timestamp(r["t"])))
        c = D.evaluate(ctrl)
        res["control_random_entry"] = {k: c.get(k) for k in ("n", "mean_r", "win", "p")}
        res["beats_control"] = bool(res.get("n") and c.get("n") and res["mean_r"] > c["mean_r"])
        res["by_market"] = per
        rep["variants"][name] = res
        print(name, json.dumps(res), flush=True)
    rep["passed"] = [k for k, v in rep["variants"].items() if v["pass"] and v["beats_control"]]
    (OUT / "report.json").write_text(json.dumps(rep, indent=2, default=str))
    return rep


if __name__ == "__main__":
    run()
