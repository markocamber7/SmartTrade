"""Informativna provjera klastera za krug 51 (kripto dnevni trend, svemir bez preživljavanja): p iz mjesečnog
zbroja R portfelja (jednaki rizik po tradeu, mjeseci bez tradea = 0). Presuda kruga 51 se ne mijenja.

PYTHONPATH=. python -m lab.cluster51  → lab/output/cluster51.json
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from lab.cluster_check import monthly_sum_p
from lab.survivor51 import END, OUT, START, trades_for, universe


def main() -> None:
    data = {f.stem: pd.read_pickle(f) for f in sorted((OUT / "d").glob("*.pkl"))}
    data = {k: v for k, v in data.items() if len(v) > 150}
    uni = universe(data)
    rows = []
    for s, full in data.items():
        gap = full.index.to_series().diff() > pd.Timedelta(days=3)
        for _, d in full.groupby(gap.cumsum()):
            if len(d) < 90:
                continue
            for t in trades_for(s, d, 60, False):
                if START <= t["day"] < END and t["day"] in uni.index and bool(uni.at[t["day"], s]):
                    rows.append((t["day"], t["r"]))
    res = {"n": len(rows), **monthly_sum_p(rows, START, END)}
    for a, b in (("2018-01-01", "2022-01-01"), ("2022-01-01", "2026-12-01")):
        sub = [x for x in rows if pd.Timestamp(a, tz="UTC") <= x[0] < pd.Timestamp(b, tz="UTC")]
        res[f"{a[:4]}-{b[:4]}"] = monthly_sum_p(sub, pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC"))
    print(json.dumps(res, indent=1))
    (Path(__file__).parent / "output" / "cluster51.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
