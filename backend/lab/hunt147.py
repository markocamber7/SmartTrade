"""Krug 147 (kripto H4) i krug 148 (tjedni forex i indeksi), gramatika kruga 139.

PYTHONPATH=. python -m lab.hunt147 fetch
PYTHONPATH=. python -m lab.hunt147 <scratchpad> <kripto_h4|forex_w1|indeksi_w1> [n_ideja]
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
from lab import hunt as H
from lab import hunt138 as K
from lab import hunt139 as L
from lab.hunt138 import CLASSES, MINS, Hunt

D = Path(__file__).parent / "output" / "hunt147"
CLASSES["kripto_h4"] = {"cost": 0.0018, "swap": 0.0, "split": ("2021-01-01", "2023-01-01", "2026-12-01")}
CLASSES["forex_w1"] = {"cost": 0.0002, "swap": 0.0001, "split": ("2008-01-01", "2016-01-01", "2026-12-01")}
CLASSES["kripto_h1"] = {"cost": 0.0018, "swap": 0.0, "split": ("2021-01-01", "2023-01-01", "2026-12-01")}
CLASSES["indeksi_w1"] = {"cost": 0.0003, "swap": 0.0002, "split": ("2008-01-01", "2016-01-01", "2026-12-01")}
SEED = {"kripto_h1": "154", "kripto_h4": "147", "forex_w1": "148", "indeksi_w1": "148"}
END = pd.Timestamp("2026-12-01", tz="UTC")
# kumulativni BH bazen za kripto: krugovi 138 i 139 (isto test razdoblje, isti coinovi)
PREV = {
    "kripto_h4": [K.OUT / "kripto.json", Path(__file__).parent / "output" / "hunt139" / "kripto.json"],
    "kripto_h1": [
        K.OUT / "kripto.json",
        Path(__file__).parent / "output" / "hunt139" / "kripto.json",
        Path(__file__).parent / "output" / "hunt147" / "kripto_h4.json",
    ],
}


def fetch(tf: str = "H4") -> None:
    D.mkdir(parents=True, exist_ok=True)
    for c in K.COINS if tf == "H4" else ["BTC", "ETH"]:
        f = D / f"{c}USDT_{tf}.pkl"
        if f.exists():
            continue
        try:
            df = H.fetch(f"{c}USDT", tf, pd.Timestamp("2019-01-01", tz="UTC"), END)
        except Exception as e:  # noqa: BLE001 — par možda ne postoji
            print(c, "nema podataka", e)
            continue
        df.to_pickle(f)
        print(c, len(df), df.index[0], df.index[-1], flush=True)


def _weekly(df: pd.DataFrame) -> pd.DataFrame:
    s = df["close"].resample("W-FRI").last().dropna()
    return pd.DataFrame({"open": s, "high": s, "low": s, "close": s})


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if cls in ("kripto_h4", "kripto_h1"):
        out = {}
        for f in sorted(D.glob(f"*_{cls[-2:].upper()}.pkl")):
            d = pd.read_pickle(f)[["open", "high", "low", "close"]].astype(float)
            out[f.stem.split("USDT")[0]] = d[d.index < END]
        return out
    base = K.data(sp, cls.split("_")[0])
    start = "1900-01-01"
    return {k: _weekly(v.loc[start:]) for k, v in base.items()}


def main(scratch: str, cls: str, n: int) -> None:
    hunt = Hunt(cls, data(Path(scratch), cls))
    hunt.sigfn, hunt.nbfn = L.signals, L.neighbours
    rng = random.Random(f"{SEED[cls]}-{cls}")
    D.mkdir(parents=True, exist_ok=True)
    f = D / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    ideas = [L.random_idea(rng) for _ in range(n)]
    tf = {"kripto_h4": "H4", "kripto_h1": "H1"}.get(cls, "W1")
    for i in range(len(rows), n):
        idea = {**ideas[i], "timeframe": tf}
        rows.append({"id": i + 1, "idea": idea, "text": L.describe(idea), "result": hunt.evaluate(idea)})
        if (i + 1) % 25 == 0 or i + 1 == n:
            f.write_text(json.dumps(rows, default=float))
            print(cls, i + 1, sum("test" in r["result"] for r in rows), flush=True)
    prev = [r for p in PREV.get(cls, []) for r in json.loads(p.read_text())]
    pool = [r for r in prev if "test" in r["result"]] + [r for r in rows if "test" in r["result"]]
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
    if sys.argv[1] == "fetch":
        fetch(sys.argv[2] if len(sys.argv) > 2 else "H4")
    else:
        main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1500)
