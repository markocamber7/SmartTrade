"""Krug 161: susjedi (parametri × 0,8 / × 1,2) svakog noćnog pobjednika u TEST razdoblju.

PYTHONPATH=. python -m lab.nbr161 <scratchpad>  → lab/output/nbr161.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from lab import hunt139 as L
from lab.hunt138 import Hunt
from lab.night_rank import test_trades
from lab.night_report import SOURCES, O, sets_for


def main(scratch: str) -> None:
    from lab.hunt140 import CLASSES as _c140  # noqa: F401
    from lab.hunt147 import CLASSES as _c147  # noqa: F401

    sp = Path(scratch)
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
        for r in wins:
            base = r["result"]["test"]["mean_r"]
            nb = []
            for idea in h.nbfn(r["idea"]):
                tr = [x for _, x in test_trades(h, idea, h.cost, h.swap)]
                nb.append(float(np.mean(tr)) if tr else None)
            vals = [x for x in nb if x is not None]
            share = sum(x > 0 for x in vals) / len(nb) if nb else 0.0
            row = {
                "krug": rnd,
                "klasa": cls,
                "id": r["id"],
                "pravilo": r["text"],
                "susjeda": len(nb),
                "udio_pozitivnih": share,
                "omjer_medijan": float(np.median(vals) / base) if vals else None,
                "robusno": share >= 2 / 3,
            }
            out.append(row)
            print(
                rnd,
                cls,
                r["id"],
                len(nb),
                round(share, 2),
                row["omjer_medijan"] and round(row["omjer_medijan"], 2),
                flush=True,
            )
    (O / "nbr161.json").write_text(json.dumps(out, indent=1))
    for cls in sorted({r["klasa"] for r in out}):
        s = [r for r in out if r["klasa"] == cls]
        print(
            cls,
            "robusno",
            sum(r["robusno"] for r in s),
            "/",
            len(s),
            "medijan omjera",
            np.median([r["omjer_medijan"] for r in s if r["omjer_medijan"] is not None]),
        )


if __name__ == "__main__":
    main(sys.argv[1])
