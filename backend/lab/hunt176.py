"""Krug 176: još 3 000 H4 pravila za zlato; BH kumulativno s krugovima 140, 142, 150, 157 i 175.

PYTHONPATH=. python -m lab.hunt176 <zlato|forex_h4> [n_ideja]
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
from lab.hunt140 import D, data
from lab.hunt150 import OUT as OUT150
from lab.hunt157 import OUT as OUT157

OUT175 = Path(__file__).parent / "output" / "hunt175"

OUT = Path(__file__).parent / "output" / "hunt176"
PREV = {
    "zlato": [
        D / "zlato.json",
        D / "zlato_h1.json",
        OUT150 / "zlato.json",
        OUT157 / "zlato.json",
        OUT175 / "zlato.json",
    ],
    "forex_h4": [
        D / "forex_h4.json",
        D / "forex_h1.json",
        OUT150 / "forex_h4.json",
        OUT157 / "forex_h4.json",
        OUT175 / "forex_h4.json",
    ],
}
_H: Hunt | None = None


def _init(cls: str) -> None:
    global _H
    _H = Hunt(cls, data(cls))
    _H.sigfn, _H.nbfn = L.signals, L.neighbours


def _eval(item: tuple[int, dict]) -> dict:
    i, idea = item
    assert _H is not None
    return {"id": i + 1, "idea": idea, "text": L.describe(idea), "result": _H.evaluate(idea)}


def main(cls: str, n: int = 3000, procs: int = 4) -> None:
    rng = random.Random(f"176-{cls}")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [{**L.random_idea(rng), "timeframe": "H4"} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(procs, initializer=_init, initargs=(cls,)) as pool:
        for r in pool.imap(_eval, todo, chunksize=4):
            rows.append(r)
            if len(rows) % 50 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
                print(cls, len(rows), sum("test" in x["result"] for x in rows), flush=True)
    prev = [r for p in PREV[cls] for r in json.loads(p.read_text())]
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
    print(cls, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool_))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3000)
