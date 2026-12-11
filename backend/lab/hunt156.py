"""Krug 156: kripto lov na novom svemiru (coinovi izvan lova 138/139/147), presuda po mjesečnom zbroju R portfelja.

PYTHONPATH=. python -m lab.hunt156 [n_ideja]  → lab/output/hunt156/kripto_novi.json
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
from lab.hunt138 import CLASSES, COINS, MINS, Hunt, trade_list

O = Path(__file__).parent / "output"
D = O / "hunt156"
CLS = "kripto_novi"
CLASSES[CLS] = {"cost": 0.0025, "swap": 0.0, "split": ("2021-01-01", "2023-01-01", "2026-12-01")}
END = pd.Timestamp("2026-12-01", tz="UTC")
STABLE = ("USDC", "TUSD", "BUSD", "PAX", "USDS", "USDP", "DAI", "FDUSD", "EUR", "GBP", "AUD", "USDSOLD")


def universe() -> dict[str, pd.DataFrame]:
    out = {}
    excl = {f"{c}USDT" for c in COINS}
    for f in sorted((O / "survivor51" / "d").glob("*.pkl")):
        base = f.stem.removesuffix("USDT")
        if f.stem in excl or base in STABLE or base.endswith(("UP", "DOWN", "BULL", "BEAR")):
            continue
        d = pd.read_pickle(f)[["open", "high", "low", "close"]].astype(float)
        d = d[d.index < END]
        if len(d) >= 730 and d.index[0] < pd.Timestamp("2020-07-01", tz="UTC"):
            out[base] = d
    return out


def live_symbols() -> list[str]:
    """Coinovi svemira koji se još trguju (podaci do kraja studenog 2026) — za papirnato praćenje."""
    return [f"{k}USDT" for k, d in universe().items() if d.index[-1] >= END - pd.Timedelta(days=2)]


_H: Hunt | None = None


def _init() -> None:
    global _H
    _H = Hunt(CLS, universe())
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
        res["test_month"] = monthly_sum_p(tr, _H.split[1], _H.split[2])
    return {"id": i + 1, "idea": idea, "text": L.describe(idea), "result": res}


def main(n: int = 1500) -> None:
    D.mkdir(parents=True, exist_ok=True)
    f = D / f"{CLS}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    rng = random.Random("156")
    ideas = [{**L.random_idea(rng), "timeframe": "D"} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init) as pool:
        for r in pool.imap(_eval, todo, chunksize=2):
            rows.append(r)
            if len(rows) % 20 == 0 or len(rows) == n:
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
    print(CLS, "coinova", len(universe()), Counter(r["result"]["verdict"] for r in rows))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1500)
