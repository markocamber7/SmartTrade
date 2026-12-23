"""Krug 205: H4 hunt on 20 years of OANDA data (HF bunqi), reversed split: train 2014-19, valid 2020-26, test 2005-13.

PYTHONPATH=. python -m lab.hunt205 prep <hf60_dir>          # parquet->CSV done separately; CSV -> H4 pickles
PYTHONPATH=. python -m lab.hunt205 run <zlato|forex|indeksi> [n]
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter
from multiprocessing import Pool
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab import hunt139 as L
from lab.hunt138 import CLASSES, MINS, Hunt

OUT = Path(__file__).parent / "output" / "hunt205"
SYMS = {
    "zlato": ["XAUUSD"],
    "forex": ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"],
    "indeksi": ["SPX500USD", "NAS100USD", "US30USD", "DE30EUR", "UK100GBP", "JP225USD"],
}
COST = {"zlato": (0.00025, 0.0002), "forex": (0.00016, 0.0001), "indeksi": (0.0003, 0.0002)}
T0, T1, V1, END = (pd.Timestamp(x, tz="UTC") for x in ("2005-01-01", "2014-01-01", "2020-01-01", "2026-12-01"))
for _c, (_cost, _swap) in COST.items():
    CLASSES[f"o205_{_c}"] = {"cost": _cost, "swap": _swap, "split": ("2020-01-01", "2026-12-01", "2026-12-01")}


def h4(h: pd.DataFrame, offset: int = 0) -> pd.DataFrame:
    h = h[h.index.weekday < 5]
    g = h.resample("4h", offset=f"{offset}h", label="left", closed="left")
    d = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    return d.dropna()


def h1(sym: str) -> pd.DataFrame:
    return pd.read_pickle(OUT / f"{sym}_H1.pkl")


def data(cls: str, offset: int = 0) -> dict[str, pd.DataFrame]:
    out = {}
    for s in SYMS[cls]:
        d = h4(h1(s), offset)
        out[s] = d[(d.index >= T0) & (d.index < END)]
    return out


def prep(csv_dir: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for f in sorted(csv_dir.glob("*.csv")):
        raw = pd.read_csv(f)
        h = raw.set_index(pd.to_datetime(raw.pop("time"), unit="s", utc=True))
        h = h[~h.index.duplicated()].sort_index()[["open", "high", "low", "close"]].astype(float)
        h.to_pickle(OUT / f"{f.stem}_H1.pkl")
        print(f.stem, len(h), h.index[0], h.index[-1], flush=True)


class Hunt205(Hunt):
    """Reversed split: test is the oldest period. Luck uses the validation segment (split[0]..split[1])."""

    def parts(self, idea: dict[str, Any]) -> dict[str, list[float]]:
        p: dict[str, list[float]] = {"train": [], "valid": [], "test": []}
        for df in self.sets.values():
            for ts, r in self.backtest(df, idea):
                k = "test" if ts < T1 else "train" if ts < V1 else "valid" if ts < END else None
                if k:
                    p[k].append(r)
        return p


_H: Hunt205 | None = None


def _init(cls: str) -> None:
    global _H
    _H = Hunt205(f"o205_{cls}", data(cls))
    _H.sigfn, _H.nbfn = L.signals, L.neighbours


def _eval(item: tuple[int, dict]) -> dict:
    i, idea = item
    assert _H is not None
    return {"id": i + 1, "idea": idea, "text": L.describe(idea), "result": _H.evaluate(idea)}


def run(cls: str, n: int = 3000, procs: int = 4) -> None:
    rng = random.Random(f"205-{cls}")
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
    pool_ = [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test"]["p"] if r["result"]["test"]["p"] is not None else 1.0 for r in pool_])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    for r, m in zip(pool_, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(cls, Counter(r["result"]["verdict"] for r in rows), "do testa", len(pool_))


if __name__ == "__main__":
    if sys.argv[1] == "prep":
        prep(Path(sys.argv[2]))
    else:
        run(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3000)
