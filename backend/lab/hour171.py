"""Krug 171: sezonalnost po satu (londonsko vrijeme) na EURUSDT i PAXGUSDT H1; sati birani samo na treningu.

PYTHONPATH=. python -m lab.hour171  → lab/output/hour171.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from engine.stats import benjamini_hochberg, p_value_positive_mean

O = Path(__file__).parent / "output"
SYMS = {"EURUSDT": 0.00016, "PAXGUSDT": 0.00025}
TRAIN = ("2020-09-01", "2024-01-01")
TEST = ("2024-01-01", "2026-12-01")
T_MIN = 2.5


def load(sym: str) -> pd.DataFrame:
    d = pd.read_pickle(O / "hunt140" / f"{sym}_H1.pkl")[["open", "close"]].astype(float)
    d.index = d.index.tz_convert("Europe/London")
    d = d[d.index.weekday < 5].copy()
    d["r"] = np.log(d.close / d.open)
    d["h"] = d.index.hour
    d["day"] = d.index.normalize()
    return d


def pick(tr: pd.DataFrame) -> list[dict]:
    g = tr.groupby("h").r.agg(["mean", "std", "count"])
    g["t"] = g["mean"] / (g["std"] / np.sqrt(g["count"]))
    return [{"h": int(h), "sign": int(np.sign(row.t)), "t": float(row.t), "mean_bp": float(row["mean"] * 1e4)}
            for h, row in g.iterrows() if abs(row.t) >= T_MIN]  # fmt: skip


def blocks(sel: list[dict]) -> list[tuple[int, int, int]]:
    out: list[list[int]] = []
    for s in sorted(sel, key=lambda x: x["h"]):
        if out and s["h"] == out[-1][1] + 1 and s["sign"] == out[-1][2]:
            out[-1][1] = s["h"]
        else:
            out.append([s["h"], s["h"], s["sign"]])
    return [tuple(b) for b in out]  # type: ignore[misc]


def trades(d: pd.DataFrame, bl: list[tuple[int, int, int]], cost: float) -> pd.DataFrame:
    rows = []
    for day, g in d.groupby("day"):
        g = g.set_index("h")
        for a, b, s in bl:
            if a in g.index and b in g.index and set(range(a, b + 1)) <= set(g.index):
                gross = s * (g.loc[b, "close"] / g.loc[a, "open"] - 1)
                rows.append({"day": day, "block": f"{a}-{b + 1}h", "net": gross - cost})
    return pd.DataFrame(rows)


def main() -> None:
    res = {}
    for sym, cost in SYMS.items():
        d = load(sym)
        tr = d[
            (d.index >= pd.Timestamp(TRAIN[0], tz="Europe/London"))
            & (d.index < pd.Timestamp(TRAIN[1], tz="Europe/London"))
        ]
        te = d[
            (d.index >= pd.Timestamp(TEST[0], tz="Europe/London"))
            & (d.index < pd.Timestamp(TEST[1], tz="Europe/London"))
        ]
        sel = pick(tr)
        bl = blocks(sel)
        r: dict = {"selected": sel, "blocks": [f"{a}-{b + 1}h {'long' if s > 0 else 'short'}" for a, b, s in bl]}
        if not bl:
            r["verdict"] = "nema kandidata"
            res[sym] = r
            print(sym, r)
            continue
        for name, part in (("train", tr), ("test", te)):
            t = trades(part, bl, cost)
            m = t.groupby(t.day.dt.tz_localize(None).dt.to_period("M")).net.sum()
            lo, hi = TRAIN if name == "train" else TEST
            m = m.reindex(pd.period_range(lo, pd.Timestamp(hi) - pd.Timedelta(days=1), freq="M"), fill_value=0.0)
            pos, neg = t.net[t.net > 0].sum(), -t.net[t.net < 0].sum()
            r[name] = {
                "n": len(t),
                "mean_bp": float(t.net.mean() * 1e4),
                "win": float((t.net > 0).mean()),
                "pf": float(pos / neg) if neg else None,
                "p_month_sum": float(p_value_positive_mean(m.to_numpy())),
                "by_year_bp": {int(y): float(v * 1e4) for y, v in t.groupby(t.day.dt.year).net.mean().items()},
                "by_block_bp": {k: float(v * 1e4) for k, v in t.groupby("block").net.mean().items()},
            }
        res[sym] = r
        print(
            sym,
            r["blocks"],
            "train",
            round(r["train"]["mean_bp"], 2),
            "test",
            {k: r["test"][k] for k in ("n", "mean_bp", "win", "pf", "p_month_sum")},
        )
    cand = [s for s in res if "test" in res[s]]
    mask = benjamini_hochberg(np.array([res[s]["test"]["p_month_sum"] for s in cand]), 0.05)[0] if cand else []
    for s, m in zip(cand, mask, strict=True):
        te = res[s]["test"]
        ok = bool(m) and te["mean_bp"] > 0
        sus = (te["pf"] or 0) > 2 or te["win"] > 0.7
        res[s]["verdict"] = ("sumnja na grešku" if sus else "prošao") if ok else "pao"
        print(s, res[s]["verdict"])
    (O / "hour171.json").write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
