"""Krug 155: vanjski uvjet iz drugog tržišta (zlato | EUR, forex | zlato, altcoini | BTC), mehanika kruga 143.

PYTHONPATH=. python -m lab.hunt155 <zlato_x|forex_x|kripto_x> [n_ideja]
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
from lab.hunt138 import CLASSES, COINS, MINS, Hunt

O = Path(__file__).parent / "output"
OUT = O / "hunt155"
H140 = O / "hunt140"
CLASSES["zlato_x"] = {"cost": 0.00025, "swap": 0.0002, "split": ("2023-01-01", "2025-01-01", "2026-12-01")}
CLASSES["forex_x"] = {"cost": 0.00016, "swap": 0.0001, "split": ("2023-01-01", "2025-01-01", "2026-12-01")}
CLASSES["kripto_x"] = {"cost": 0.0018, "swap": 0.0, "split": ("2021-01-01", "2023-01-01", "2026-12-01")}
END = pd.Timestamp("2026-12-01", tz="UTC")
PREV = {
    "zlato_x": [
        H140 / "zlato.json",
        H140 / "zlato_h1.json",
        O / "hunt150" / "zlato.json",
        O / "hunt153" / "zlato_d.json",
    ],
    "forex_x": [H140 / "forex_h4.json", H140 / "forex_h1.json", O / "hunt150" / "forex_h4.json"],
    "kripto_x": [
        O / "hunt138" / "kripto.json",
        O / "hunt139" / "kripto.json",
        O / "hunt147" / "kripto_h4.json",
        O / "hunt147" / "kripto_h1.json",
    ],
}
XNAME = {"zlato_x": "EURUSD", "forex_x": "zlato (PAXG)", "kripto_x": "BTC"}


def _h4(sym: str) -> pd.DataFrame:
    d = pd.read_pickle(H140 / f"{sym}_H4.pkl")[["open", "high", "low", "close"]]
    d = d[d.index < END]
    return d[d.index.weekday < 5]


def _d(coin: str) -> pd.DataFrame:
    d = pd.read_pickle(O / "survivor51" / "d" / f"{coin}USDT.pkl")[["open", "high", "low", "close"]].astype(float)
    return d[d.index < END]


def data(cls: str) -> dict[str, pd.DataFrame]:
    if cls == "zlato_x":
        x, syms = _h4("EURUSDT")["close"], {"PAXG": _h4("PAXGUSDT")}
    elif cls == "forex_x":
        x, syms = _h4("PAXGUSDT")["close"], {"EUR": _h4("EURUSDT"), "GBP": _h4("GBPUSDT")}
    else:
        x, syms = _d("BTC")["close"], {c: _d(c) for c in COINS if c != "BTC"}
    out = {}
    for k, df in syms.items():
        df = df.copy()
        df["x"] = x.reindex(df.index)
        out[k] = df.dropna(subset=["x"])
    return out


def main(cls: str, n: int = 1500) -> None:
    g = X.grammar("indeksi")
    hunt = Hunt(cls, data(cls))
    hunt.sigfn, hunt.nbfn = X.signals, X.make_neighbours(g)
    rng = random.Random(f"155-{cls}")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [X.random_idea(rng, g) for _ in range(n)]
    tf = "D" if cls == "kripto_x" else "H4"
    for i in range(len(rows), n):
        idea = {**ideas[i], "timeframe": tf}
        rows.append({"id": i + 1, "idea": idea, "text": X.describe(idea, XNAME[cls]), "result": hunt.evaluate(idea)})
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print(cls, i + 1, sum("test" in r["result"] for r in rows), flush=True)
    prev = [r for p in PREV[cls] if p.exists() for r in json.loads(p.read_text()) if "test" in r["result"]]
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
    print(cls, Counter(r["result"]["verdict"] for r in rows), "BH bazen", len(pool))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1500)
