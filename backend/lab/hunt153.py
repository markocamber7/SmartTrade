"""Krug 153: lov na dnevnom zlatu (PAXG); BH kumulativno sa zlatom 140, 142 i 150.

PYTHONPATH=. python -m lab.hunt153 [n_ideja]
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab import hunt139 as L
from lab.hunt138 import CLASSES, MINS, Hunt

O = Path(__file__).parent / "output"
OUT = O / "hunt153"
CLASSES["zlato_d"] = {"cost": 0.00025, "swap": 0.0002, "split": ("2023-01-01", "2025-01-01", "2026-12-01")}
PREV = [O / "hunt140" / "zlato.json", O / "hunt140" / "zlato_h1.json", O / "hunt150" / "zlato.json"]


def data() -> dict[str, pd.DataFrame]:
    k = json.loads((O / "cot115" / "PAXGUSDT_1d.json").read_text())
    idx = pd.to_datetime([x[0] for x in k], unit="ms", utc=True)
    df = pd.DataFrame(
        {c: [float(x[i]) for x in k] for i, c in ((1, "open"), (2, "high"), (3, "low"), (4, "close"))}, index=idx
    )
    df = df[(df.index < pd.Timestamp("2026-12-01", tz="UTC")) & (df.index.weekday < 5)]
    return {"PAXG": df[~df.index.duplicated()].sort_index()}


def main(n: int = 1500) -> None:
    hunt = Hunt("zlato_d", data())
    hunt.sigfn, hunt.nbfn = L.signals, L.neighbours
    rng = random.Random("153-zlato_d")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "zlato_d.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [L.random_idea(rng) for _ in range(n)]
    for i in range(len(rows), n):
        idea = {**ideas[i], "timeframe": "D"}
        rows.append({"id": i + 1, "idea": idea, "text": L.describe(idea), "result": hunt.evaluate(idea)})
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print("zlato_d", i + 1, sum("test" in r["result"] for r in rows), flush=True)
    prev = [r for p in PREV for r in json.loads(p.read_text()) if "test" in r["result"]]
    pool = prev + [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["p"] is not None else 1.0 for r in pool])
    keep = dict(zip([id(r) for r in pool], benjamini_hochberg(pv, 0.05)[0], strict=True)) if len(pv) else {}
    for r in rows:
        if "test" not in r["result"]:
            continue
        te = r["result"]["test"]
        ok = bool(keep[id(r)]) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print("zlato_d", Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1500)
