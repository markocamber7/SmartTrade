"""Krug 141: lov na valutama tržišta u razvoju (dnevno, FRED), gramatika kruga 139.

PYTHONPATH=. python -m lab.hunt141 <scratchpad> [n_ideja]
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from engine.stats import benjamini_hochberg
from lab import hunt139 as L
from lab.hunt138 import CLASSES, MINS, Hunt, _close_only
from lab.rsi81 import read

OUT = Path(__file__).parent / "output" / "hunt141"
CLASSES["forex_em"] = {"cost": 0.0005, "swap": 0.0002, "split": ("2010-01-01", "2018-01-01", "2026-12-01")}
EM = {
    "BRL": ("fred128", "DEXBZUS"),
    "INR": ("fred128", "DEXINUS"),
    "MYR": ("fred128", "DEXMAUS"),
    "MXN": ("fred128", "DEXMXUS"),
    "ZAR": ("fred128", "DEXSFUS"),
    "SGD": ("fred128", "DEXSIUS"),
    "TWD": ("fred128", "DEXTAUS"),
    "THB": ("fred128", "DEXTHUS"),
    "KRW": ("fred114", "DEXKOUS"),
}


def main(scratch: str, n: int = 2000) -> None:
    sp = Path(scratch)
    sets = {k: _close_only(1 / read(sp / d, sid).loc["1995-01-01":]) for k, (d, sid) in EM.items()}
    hunt = Hunt("forex_em", sets)
    hunt.sigfn, hunt.nbfn = L.signals, L.neighbours
    rng = random.Random("141")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "forex_em.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [L.random_idea(rng) for _ in range(n)]
    for i in range(len(rows), n):
        rows.append({"id": i + 1, "idea": ideas[i], "text": L.describe(ideas[i]), "result": hunt.evaluate(ideas[i])})
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print("forex_em", i + 1, sum("test" in r["result"] for r in rows), flush=True)
    pool = [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["p"] is not None else 1.0 for r in pool])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    for r, m in zip(pool, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print("forex_em", Counter(r["result"]["verdict"] for r in rows))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 2000)
