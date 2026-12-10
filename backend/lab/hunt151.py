"""Krug 151: lov na indeksima s vanjskim X = kreditni raspon (BAA10Y) ili nagib krivulje (T10Y2Y), X pomaknut 1 dan.

PYTHONPATH=. python -m lab.hunt151 <scratchpad> <kredit|krivulja> [n_ideja]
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
from lab import hunt143 as X
from lab.hunt138 import MINS, Hunt, _close_only
from lab.rsi81 import read

O = Path(__file__).parent / "output"
OUT = O / "hunt151"
SERIES = {"kredit": "BAA10Y", "krivulja": "T10Y2Y"}


def data(sp: Path, kind: str) -> dict[str, pd.DataFrame]:
    x = read(sp / "fred151", SERIES[kind])
    x.index = pd.DatetimeIndex(x.index).tz_localize("UTC")
    out = {}
    for k, (d, s) in {"NDX": ("fred81", "NASDAQ100"), "SPX": ("fred81", "SP500"), "DJIA": ("fred102", "DJIA")}.items():
        df = _close_only(read(sp / d, s).loc["1990-01-01":])
        df["x"] = x.reindex(df.index).ffill().shift(1)
        out[k] = df.dropna(subset=["x"])
    return out


def main(scratch: str, kind: str, n: int = 1500) -> None:
    g = X.grammar("indeksi")
    hunt = Hunt("indeksi_x", data(Path(scratch), kind))
    hunt.sigfn, hunt.nbfn = X.signals, X.make_neighbours(g)
    rng = random.Random(f"151-{kind}")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{kind}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [X.random_idea(rng, g) for _ in range(n)]
    name = {"kredit": "kreditni raspon BAA10Y", "krivulja": "nagib krivulje 10g-2g"}[kind]
    for i in range(len(rows), n):
        rows.append(
            {"id": i + 1, "idea": ideas[i], "text": X.describe(ideas[i], name), "result": hunt.evaluate(ideas[i])}
        )
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print(kind, i + 1, sum("test" in r["result"] for r in rows), flush=True)
    files = [O / "hunt138" / "indeksi.json", O / "hunt139" / "indeksi.json", O / "hunt143" / "indeksi.json"]
    files += [OUT / f"{k}.json" for k in SERIES if k != kind]
    prev = [r for p in files if p.exists() for r in json.loads(p.read_text()) if "test" in r["result"]]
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
    print(kind, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1500)
