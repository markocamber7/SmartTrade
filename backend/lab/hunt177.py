"""Krug 177: još 3 000 H1 pravila za zlato (PAXG); BH kumulativno sa svim zlatnim krugovima.

PYTHONPATH=. python -m lab.hunt177 [n_ideja]  → lab/output/hunt177/zlato_h1.json
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from engine.stats import benjamini_hochberg
from lab import hunt139 as L
from lab.hunt138 import MINS, Hunt
from lab.hunt142 import data

O = Path(__file__).parent / "output"
OUT = O / "hunt177"
CLS = "zlato_h1"
PREV = [
    O / "hunt140" / "zlato.json",
    O / "hunt140" / "zlato_h1.json",
    O / "hunt150" / "zlato.json",
    O / "hunt157" / "zlato.json",
    O / "hunt175" / "zlato.json",
    O / "hunt176" / "zlato.json",
]
_H: Hunt | None = None


def _init() -> None:
    global _H
    _H = Hunt(CLS, data(CLS))
    _H.sigfn, _H.nbfn = L.signals, L.neighbours


def _eval(item: tuple[int, dict]) -> dict:
    i, idea = item
    assert _H is not None
    return {"id": i + 1, "idea": idea, "text": L.describe(idea), "result": _H.evaluate(idea)}


def main(n: int = 3000) -> None:
    rng = random.Random(f"177-{CLS}")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{CLS}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [{**L.random_idea(rng), "timeframe": "H1"} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init) as pool:
        for r in pool.imap(_eval, todo, chunksize=4):
            rows.append(r)
            if len(rows) % 50 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
                print(CLS, len(rows), sum("test" in x["result"] for x in rows), flush=True)
    prev = [r for p in PREV for r in json.loads(p.read_text())]
    pool_ = [r for r in prev if "test" in r["result"]] + [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["p"] is not None else 1.0 for r in pool_])
    keep = dict(zip([id(r) for r in pool_], benjamini_hochberg(pv, 0.05)[0], strict=True)) if len(pv) else {}
    for r in rows:
        if "test" not in r["result"]:
            continue
        te = r["result"]["test"]
        ok = bool(keep[id(r)]) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(CLS, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool_))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3000)
