"""Krug 169: lov s vanjskim uvjetom x (pomaknut 1 dan), presuda po mjesečnom zbroju R portfelja.

Klase: sektori (bez x), forex_nafta (x = WTI), forex_prinos (x = DGS10), zlato_gvz (x = GVZ), zlato_realni (x = DFII10).
PYTHONPATH=. python -m lab.hunt169 <scratchpad> <klasa> [n_ideja]  → lab/output/hunt169/<klasa>.json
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
from lab import hunt143 as X
from lab.cluster_check import monthly_sum_p
from lab.hunt138 import CLASSES, MINS, Hunt, T, _close_only, trade_list
from lab.rsi81 import read

O = Path(__file__).parent / "output"
D = O / "hunt169"
FX = {"cost": 0.0002, "swap": 0.0001, "split": ("2010-01-01", "2018-01-01", "2026-12-01")}
AU = {"cost": 0.00025, "swap": 0.0002, "split": ("2023-01-01", "2025-01-01", "2026-12-01")}
CLASSES["sektori"] = {"cost": 0.0003, "swap": 0.0002, "split": ("2017-01-01", "2021-01-01", "2026-12-01")}
CLASSES["forex_nafta"] = FX
CLASSES["forex_prinos"] = FX
CLASSES["zlato_gvz"] = AU
CLASSES["zlato_realni"] = AU
SECT = ["10", "15", "20", "30", "35", "50", "55", "60", "65"]
XSRC = {
    "forex_nafta": ("fred73", "DCOILWTICO", "WTI nafta (jučer)"),
    "forex_prinos": ("fred106", "DGS10", "US 10g prinos (jučer)"),
    "zlato_gvz": ("fred102", "GVZCLS", "GVZ (jučer)"),
    "zlato_realni": ("fred137", "DFII10", "US 10g realni prinos (jučer)"),
}
END = pd.Timestamp("2026-12-01", tz="UTC")
SEED = "169"  # krug 170 je (greškom) pokrenut s ovim sjemenom; 172 ga postavlja na "172"


def _xprev(sp: Path, cls: str, idx: pd.DatetimeIndex) -> pd.Series:
    """x poznat tek sljedeći kalendarski dan (00:00 UTC) — nema pogleda unaprijed."""
    d, name, _ = XSRC[cls]
    x = read(sp / d, name).dropna()
    x.index = pd.DatetimeIndex(x.index).tz_localize("UTC") + pd.Timedelta(days=1)
    x = x[~x.index.duplicated()]
    return x.reindex(x.index.union(idx)).ffill().reindex(idx)


def data(sp: Path, cls: str) -> dict[str, pd.DataFrame]:
    if cls == "sektori":
        return {f"S{c}": _close_only(read(sp / "fred103", f"NASDAQNQUSB{c}").loc[:"2026-11-30"]) for c in SECT}
    if cls.startswith("forex"):
        px, _ = T.load(sp / "fred73")
        cc = ["AUD", "NZD", "CAD", "NOK"] if cls == "forex_nafta" else ["EUR", "GBP", "JPY", "CHF"]
        syms = {c: _close_only(px[c].loc["1990-01-01":"2026-11-30"]) for c in cc}
    else:
        g = pd.read_pickle(O / "hunt140" / "PAXGUSDT_H4.pkl")[["open", "high", "low", "close"]]
        g = g[(g.index < END) & (g.index.weekday < 5)]
        syms = {"PAXG": g}
    out = {}
    for k, df in syms.items():
        df = df.copy()
        df["x"] = _xprev(sp, cls, df.index)
        out[k] = df.dropna(subset=["x"])
    return out


_H: Hunt | None = None
_CLS = ""


def _init(sp: str, cls: str) -> None:
    global _H, _CLS
    _CLS = cls
    _H = Hunt(cls, data(Path(sp), cls))
    if cls == "sektori":
        _H.sigfn, _H.nbfn = L.signals, L.neighbours
    else:
        _H.sigfn, _H.nbfn = X.signals, X.make_neighbours(X.grammar("indeksi"))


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
    text = L.describe(idea) if _CLS == "sektori" else X.describe(idea, XSRC[_CLS][2])
    return {"id": i + 1, "idea": idea, "text": text, "result": res}


def main(sp: str, cls: str, n: int = 1500) -> None:
    D.mkdir(parents=True, exist_ok=True)
    f = D / f"{cls}.json"
    rows = json.loads(f.read_text()) if f.exists() else []
    rng = random.Random(f"{SEED}-{cls}")
    tf = "H4" if cls.startswith(("zlato", "eur")) else "D"
    if cls == "sektori":
        ideas = [{**L.random_idea(rng), "timeframe": tf} for _ in range(n)]
    else:
        g = X.grammar("indeksi")
        ideas = [{**X.random_idea(rng, g), "timeframe": tf} for _ in range(n)]
    todo = [(i, ideas[i]) for i in range(len(rows), n)]
    with Pool(4, initializer=_init, initargs=(sp, cls)) as pool:
        for r in pool.imap(_eval, todo, chunksize=2):
            rows.append(r)
            if len(rows) % 50 == 0 or len(rows) == n:
                f.write_text(json.dumps(rows, default=float))
                print(cls, len(rows), sum("test" in x["result"] for x in rows), flush=True)
    tested = [r for r in rows if "test" in r["result"]]
    pv = np.array([r["result"]["test_month"]["p_month_sum"] for r in tested])
    mask = benjamini_hochberg(pv, 0.05)[0] if len(pv) else []
    for r, m in zip(tested, mask, strict=True):
        te = r["result"]["test"]
        ok = bool(m) and te["n"] >= MINS[2] and (te["mean_r"] or 0) > 0
        sus = (te["pf"] or 0) > 2 or (te["win"] or 0) > 0.7
        r["result"]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao na testu"
    f.write_text(json.dumps(rows, default=float))
    print(cls, Counter(r["result"]["verdict"] for r in rows), "do testa", len(tested))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1500)
