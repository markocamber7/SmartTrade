"""Krug 162: kripto H4 lov na novom svemiru (coinovi kruga 156), presuda po mjesečnom zbroju R portfelja.

PYTHONPATH=. python -m lab.hunt162 fetch      → lab/output/hunt162/*_H4.pkl (gitignore)
PYTHONPATH=. python -m lab.hunt162 [n_ideja]  → lab/output/hunt162/kripto_novi_h4.json
PYTHONPATH=. python -m lab.hunt162 163        → krug 163 (900 ideja, BH kumulativno s 162) → kripto_novi_h4_163.json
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
from lab import hunt as H
from lab import hunt139 as L
from lab.cluster_check import monthly_sum_p
from lab.hunt138 import CLASSES, MINS, Hunt, trade_list
from lab.hunt156 import END, universe

D = Path(__file__).parent / "output" / "hunt162"
CLS = "kripto_novi_h4"
CLASSES[CLS] = {"cost": 0.0025, "swap": 0.0, "split": ("2021-01-01", "2023-01-01", "2026-12-01")}


def fetch() -> None:
    D.mkdir(parents=True, exist_ok=True)
    for c, d in universe().items():
        f = D / f"{c}_H4.pkl"
        if f.exists():
            continue
        try:
            df = H.fetch(f"{c}USDT", "H4", max(d.index[0], pd.Timestamp("2019-01-01", tz="UTC")), END)
        except Exception as e:  # noqa: BLE001 — par možda nema H4 podataka
            print(c, "nema podataka", e, flush=True)
            continue
        df.to_pickle(f)
        print(c, len(df), df.index[0], df.index[-1], flush=True)


def data() -> dict[str, pd.DataFrame]:
    out = {}
    for f in sorted(D.glob("*_H4.pkl")):
        d = pd.read_pickle(f)[["open", "high", "low", "close"]].astype(float)
        out[f.stem.removesuffix("_H4")] = d[d.index < END]
    return out


_H: Hunt | None = None


def _init() -> None:
    global _H
    _H = Hunt(CLS, data())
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


def main(n: int = 600, seed: str = "162", prev: list[Path] | None = None) -> None:
    f = D / (f"{CLS}.json" if seed == "162" else f"{CLS}_{seed}.json")
    rows = json.loads(f.read_text()) if f.exists() else []
    rng = random.Random(seed)
    ideas = [{**L.random_idea(rng), "timeframe": "H4"} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init) as pool:
        for r in pool.imap(_eval, todo, chunksize=1):
            rows.append(r)
            if len(rows) % 10 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
                print(CLS, len(rows), sum("test" in x["result"] for x in rows), flush=True)
    older = [r for p in prev or [] for r in json.loads(p.read_text()) if "test" in r["result"]]
    tested = [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test_month"]["p_month_sum"] for r in older + tested])
    mask = benjamini_hochberg(pv, 0.05)[0][len(older) :] if len(pv) else []
    for r, m in zip(tested, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(CLS, "coinova", len(data()), Counter(r["result"]["verdict"] for r in rows))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "fetch":
        fetch()
    elif len(sys.argv) > 1 and sys.argv[1] == "163":
        main(900, "163", [D / f"{CLS}.json"])
    else:
        main(int(sys.argv[1]) if len(sys.argv) > 1 else 600)
