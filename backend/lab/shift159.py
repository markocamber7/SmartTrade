"""Krug 159: 15 kripto H4 prolaza (krug 147) na H4 svijećama pomaknutim +1/+2/+3 h (iz H1), test 2023-01 → 2026-11.

PYTHONPATH=. python -m lab.shift159  → lab/output/shift159.json
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from lab import hunt as H
from lab import hunt139 as L
from lab.hunt138 import COINS, trade_list
from lab.hunt147 import CLASSES, END, D

O = Path(__file__).parent / "output"
A = pd.Timestamp("2023-01-01", tz="UTC")


def h1(c: str) -> pd.DataFrame:
    f = D / f"{c}USDT_H1.pkl"
    if not f.exists():
        df = H.fetch(f"{c}USDT", "H1", pd.Timestamp("2019-01-01", tz="UTC"), END)
        df.to_pickle(f)
        print(c, len(df), df.index[0], flush=True)
    d = pd.read_pickle(f)[["open", "high", "low", "close"]].astype(float)
    return d[d.index < END]


def bars(h: pd.DataFrame, offset: int) -> pd.DataFrame:
    g = h.resample("4h", offset=f"{offset}h", label="left", closed="left")
    d = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    return d.dropna()


def main() -> None:
    c = CLASSES["kripto_h4"]
    frames = {k: {} for k in range(4)}
    for coin in COINS:
        h = h1(coin)
        for k in range(4):
            frames[k][coin] = bars(h, k)
    wins = [
        r
        for r in json.loads((D / "kripto_h4.json").read_text())
        if r["result"]["verdict"] in ("prošao", "sumnja na grešku")
    ]
    out = []
    for r in wins:
        row = {"krug": 147, "id": r["id"], "pravilo": r["text"], "original_test": r["result"]["test"], "pomaci": {}}
        for k, fr in frames.items():
            tr = []
            for df in fr.values():
                sig = L.signals(df, r["idea"])
                tr += [
                    t["net_r"]
                    for t in trade_list(df, r["idea"], c["cost"], c["swap"], sig)
                    if A <= t["signal_ts"] < END
                ]
            row["pomaci"][f"+{k}h"] = H.stats(tr)
        row["robusno"] = all((row["pomaci"][f"+{k}h"]["mean_r"] or 0) > 0 for k in (1, 2, 3))
        out.append(row)
        print(
            r["id"],
            {k: (v["n"], round(v["mean_r"] or 0, 3)) for k, v in row["pomaci"].items()},
            "orig",
            r["result"]["test"]["n"],
            round(r["result"]["test"]["mean_r"], 3),
            row["robusno"],
            flush=True,
        )
    (O / "shift159.json").write_text(json.dumps(out, indent=1, default=float))
    print("robusno", sum(r["robusno"] for r in out), "/", len(out))


if __name__ == "__main__":
    main()
