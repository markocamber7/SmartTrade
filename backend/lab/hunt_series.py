"""Krugovi 178–185: serija nastavaka H4 lova (zlato, forex_h4) s kumulativnim BH, i MTF lov (180, 181).

PYTHONPATH=. python -m lab.hunt_series <krug> <klasa> [n_ideja] [scratchpad]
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
from lab.hunt138 import MINS, Hunt
from lab.hunt140 import data

O = Path(__file__).parent / "output"
OUT = O / "hunt_series"
BASE = {
    "zlato": [
        O / "hunt140" / "zlato.json",
        O / "hunt140" / "zlato_h1.json",
        O / "hunt150" / "zlato.json",
        O / "hunt157" / "zlato.json",
        O / "hunt175" / "zlato.json",
        O / "hunt176" / "zlato.json",
        O / "hunt177" / "zlato_h1.json",
    ],
    "forex_h4": [
        O / "hunt140" / "forex_h4.json",
        O / "hunt140" / "forex_h1.json",
        O / "hunt150" / "forex_h4.json",
        O / "hunt157" / "forex_h4.json",
        O / "hunt175" / "forex_h4.json",
    ],
}
_H: Hunt | None = None


def prev(cls: str, rnd: int) -> list[Path]:
    later = sorted(OUT.glob(f"*_{cls}.json"), key=lambda p: int(p.name.split("_")[0]))
    return BASE[cls] + [p for p in later if int(p.name.split("_")[0]) < rnd]


def _init(cls: str) -> None:
    global _H
    _H = Hunt(cls, data(cls))
    _H.sigfn, _H.nbfn = L.signals, L.neighbours


def _eval(item: tuple[int, dict]) -> dict:
    i, idea = item
    assert _H is not None
    return {"id": i + 1, "idea": idea, "text": L.describe(idea), "result": _H.evaluate(idea)}


def random_hunt(rnd: int, cls: str, n: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{rnd}_{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    rng = random.Random(f"{rnd}-{cls}")
    ideas = [{**L.random_idea(rng), "timeframe": "H4"} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init, initargs=(cls,)) as pool:
        for r in pool.imap(_eval, todo, chunksize=4):
            rows.append(r)
            if len(rows) % 100 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
    old = [r for p in prev(cls, rnd) for r in json.loads(p.read_text())]
    pool_ = [r for r in old if "test" in r["result"]] + [r for r in rows if "test" in r["result"]]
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
    print(rnd, cls, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool_), flush=True)


def mtf(rnd: int, cls: str, n: int, sp: str) -> None:
    from lab import hunt169, hunt172

    sym = {"zlato_mtf": "PAXGUSDT", "eur_mtf": "EURUSDT"}[cls]
    hunt169.CLASSES[cls] = hunt169.AU if cls == "zlato_mtf" else hunt172.EU
    hunt169.XSRC[cls] = ("", "", f"{sym[:4]} dnevno (jučer)")

    def d(_sp: Path, c: str) -> dict[str, pd.DataFrame]:
        g = pd.read_pickle(O / "hunt140" / f"{sym}_H4.pkl")[["open", "high", "low", "close"]].astype(float)
        g = g[(g.index < hunt169.END) & (g.index.weekday < 5)].copy()
        day = g["close"].resample("1D").last().dropna()
        day.index = day.index + pd.Timedelta(days=1)  # zatvaranje dana d poznato od 00:00 dana d+1
        g["x"] = day.reindex(day.index.union(g.index)).ffill().reindex(g.index)
        return {sym[:4]: g.dropna(subset=["x"])}

    hunt169.data = d
    hunt169.SEED = str(rnd)
    hunt169.D = OUT
    hunt169.main(sp, cls, n)


if __name__ == "__main__":
    rnd, cls = int(sys.argv[1]), sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 3000
    if cls.endswith("_mtf"):
        mtf(rnd, cls, n, sys.argv[4])
    else:
        random_hunt(rnd, cls, n)
