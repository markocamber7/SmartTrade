"""Krug 140: lov na H4 — zlato (PAXG) i forex (EURUSDT, GBPUSDT), gramatika kruga 139.

PYTHONPATH=. python -m lab.hunt140 <klasa> [n_ideja]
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

D = Path(__file__).parent / "output" / "hunt140"
CLASSES["zlato"] = {"cost": 0.00025, "swap": 0.0002, "split": ("2023-01-01", "2025-01-01", "2026-12-01")}
CLASSES["forex_h4"] = {"cost": 0.00016, "swap": 0.0001, "split": ("2023-01-01", "2025-01-01", "2026-12-01")}
SYMS = {"zlato": ["PAXGUSDT"], "forex_h4": ["EURUSDT", "GBPUSDT"]}


def data(cls: str) -> dict[str, pd.DataFrame]:
    out = {}
    for s in SYMS[cls]:
        d = pd.read_pickle(D / f"{s}_H4.pkl")[["open", "high", "low", "close"]]
        d = d[d.index < pd.Timestamp("2026-12-01", tz="UTC")]
        out[s] = d[d.index.weekday < 5]
    return out


def main(cls: str, n: int = 2000) -> None:
    hunt = Hunt(cls, data(cls))
    hunt.sigfn, hunt.nbfn = L.signals, L.neighbours
    rng = random.Random(f"140-{cls}")
    f = D / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [L.random_idea(rng) for _ in range(n)]
    for i in range(len(rows), n):
        idea = {**ideas[i], "timeframe": "H4"}
        rows.append({"id": i + 1, "idea": idea, "text": L.describe(idea), "result": hunt.evaluate(idea)})
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print(cls, i + 1, sum("test" in r["result"] for r in rows), flush=True)
    pool = [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["p"] is not None else 1.0 for r in pool])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    for r, m in zip(pool, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(cls, Counter(r["result"]["verdict"] for r in rows))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2000)
