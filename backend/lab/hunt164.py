"""Krug 164: forex lov na 15 kros-parova (dnevno, FRED), presuda po mjesečnom zbroju R portfelja.

PYTHONPATH=. python -m lab.hunt164 <scratchpad> [n_ideja]  → lab/output/hunt164/forex_kros.json
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab import hunt139 as L
from lab.cluster_check import monthly_sum_p
from lab.hunt138 import CLASSES, MINS, Hunt, T, _close_only, trade_list

D = Path(__file__).parent / "output" / "hunt164"
CLS = "forex_kros"
CLASSES[CLS] = {"cost": 0.0003, "swap": 0.0001, "split": ("2010-01-01", "2018-01-01", "2026-12-01")}
CROSSES = [
    ("EUR", "JPY"), ("GBP", "JPY"), ("AUD", "JPY"), ("NZD", "JPY"), ("CAD", "JPY"), ("CHF", "JPY"),
    ("EUR", "GBP"), ("EUR", "CHF"), ("EUR", "AUD"), ("EUR", "CAD"), ("GBP", "CHF"), ("AUD", "NZD"),
    ("AUD", "CAD"), ("EUR", "NOK"), ("EUR", "SEK"),
]  # fmt: skip


def data(sp: Path) -> dict[str, pd.DataFrame]:
    px, _ = T.load(sp / "fred73")
    out = {}
    for a, b in CROSSES:
        s = (px[a] / px[b]).loc["1990-01-01":"2026-11-30"]
        out[f"{a}{b}"] = _close_only(s)
    return out


_H: Hunt | None = None


def _init(sp: str) -> None:
    global _H
    _H = Hunt(CLS, data(Path(sp)))
    _H.sigfn, _H.nbfn = L.signals, L.neighbours


def _eval(item: tuple[int, dict]) -> dict:
    i, idea = item
    assert _H is not None
    res = _H.evaluate(idea)
    if "test" in res:
        tr = []
        for df in _H.sets.values():
            for t in trade_list(df, idea, _H.cost, _H.swap, _H.sigfn(df, idea)):
                if _H.split[1] <= t["signal_ts"] < _H.split[2]:
                    tr.append((t["signal_ts"], t["net_r"]))
        res["test_month"] = {k: v for k, v in monthly_sum_p(tr, _H.split[1], _H.split[2]).items() if k != "monthly"}
    return {"id": i + 1, "idea": idea, "text": L.describe(idea), "result": res}


def main(sp: str, n: int = 3000) -> None:
    D.mkdir(parents=True, exist_ok=True)
    f = D / f"{CLS}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    rng = random.Random("164")
    ideas = [{**L.random_idea(rng), "timeframe": "D"} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init, initargs=(sp,)) as pool:
        for r in pool.imap(_eval, todo, chunksize=2):
            rows.append(r)
            if len(rows) % 50 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
                print(CLS, len(rows), sum("test" in x["result"] for x in rows), flush=True)
    tested = [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test_month"]["p_month_sum"] for r in tested])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    for r, m in zip(tested, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(CLS, Counter(r["result"]["verdict"] for r in rows))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3000)
