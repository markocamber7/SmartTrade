"""Krug 165: 3 zlatna H4 pravila (nepromijenjena) na EURUSDT, GBPUSDT, AUDUSDT H4, test 2025-01 → 2026-11.

PYTHONPATH=. python -m lab.transfer165  → lab/output/transfer165.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg
from lab import hunt as H
from lab import hunt139 as L
from lab.cluster_check import monthly_sum_p
from lab.hunt138 import trade_list
from lab.hunt140 import CLASSES, D
from lab.shift158 import RULES

O = Path(__file__).parent / "output"
A, B = pd.Timestamp("2025-01-01", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")


def main() -> None:
    c = CLASSES["forex_h4"]
    out = []
    for sym in ("EURUSDT", "GBPUSDT", "AUDUSDT"):
        df = pd.read_pickle(D / f"{sym}_H4.pkl")[["open", "high", "low", "close"]].astype(float)
        df = df[(df.index.weekday < 5) & (df.index < B)]
        for rnd, f, rid in RULES:
            r = next(x for x in json.loads(f.read_text()) if x["id"] == rid)
            tr = [
                (t["signal_ts"], t["net_r"])
                for t in trade_list(df, r["idea"], c["cost"], c["swap"], L.signals(df, r["idea"]))
                if A <= t["signal_ts"] < B
            ]
            s = H.stats([x for _, x in tr])
            m = monthly_sum_p(tr, A, B) if tr else {"p_month_sum": 1.0}
            out.append({"par": sym, "krug": rnd, "id": rid, "pravilo": r["text"], **s, "p_month_sum": m["p_month_sum"]})
    mask = benjamini_hochberg(np.array([x["p"] if x["p"] is not None else 1.0 for x in out]), 0.05)[0]
    for x, m in zip(out, mask, strict=True):
        x["prolaz"] = bool(m) and x["n"] >= 30 and (x["mean_r"] or 0) > 0 and x["p_month_sum"] < 0.05
        print(
            x["par"],
            x["krug"],
            x["id"],
            x["n"],
            round(x["mean_r"] or 0, 3),
            "p",
            round(x["p"] or 1, 4),
            "pm",
            round(x["p_month_sum"], 3),
            "PROLAZ" if x["prolaz"] else "",
        )
    (O / "transfer165.json").write_text(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    main()
