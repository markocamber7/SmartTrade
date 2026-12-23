"""Krug 158: 3 zlatna H4 prolaza na H4 svijećama pomaknutim +1/+2/+3 h (iz PAXG H1), test 2025-01 → 2026-11.

PYTHONPATH=. python -m lab.shift158  → lab/output/shift158.json
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from lab import hunt as H
from lab import hunt139 as L
from lab.hunt138 import trade_list
from lab.hunt140 import CLASSES, D

O = Path(__file__).parent / "output"
RULES = [(140, D / "zlato.json", 993), (140, D / "zlato.json", 186), (150, O / "hunt150" / "zlato.json", 801)]
A, B = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")


def bars(offset: int) -> pd.DataFrame:
    h = pd.read_pickle(D / "PAXGUSDT_H1.pkl")[["open", "high", "low", "close"]].astype(float)
    h = h[(h.index.weekday < 5) & (h.index < B)]
    g = h.resample("4h", offset=f"{offset}h", label="left", closed="left")
    d = pd.DataFrame(
        {"open": g["open"].first(), "high": g["high"].max(), "low": g["low"].min(), "close": g["close"].last()}
    )
    return d.dropna()


def main() -> None:
    c = CLASSES["zlato"]
    out = []
    frames = {k: bars(k) for k in range(4)}
    for rnd, f, rid in RULES:
        r = next(x for x in json.loads(f.read_text()) if x["id"] == rid)
        row = {"krug": rnd, "id": rid, "pravilo": r["text"], "original_test": r["result"]["test"], "pomaci": {}}
        for k, df in frames.items():
            tr = [
                t["net_r"]
                for t in trade_list(df, r["idea"], c["cost"], c["swap"], L.signals(df, r["idea"]))
                if A <= t["signal_ts"] < B
            ]
            row["pomaci"][f"+{k}h"] = H.stats(tr)
        row["robusno"] = all((row["pomaci"][f"+{k}h"]["mean_r"] or 0) > 0 for k in (1, 2, 3))
        out.append(row)
        print(
            rnd,
            rid,
            {k: (v["n"], round(v["mean_r"] or 0, 3), round(v["p"] or 1, 4)) for k, v in row["pomaci"].items()},
            "orig",
            r["result"]["test"]["n"],
            round(r["result"]["test"]["mean_r"], 3),
            "robusno",
            row["robusno"],
        )
    (O / "shift158.json").write_text(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
